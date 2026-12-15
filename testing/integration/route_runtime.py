"""Plan on a new map of the real scene. Never start a controller or send a driving goal."""
import json
import copy
import math
import os
from pathlib import Path
import signal
import socket
import struct
import subprocess
import sys
import time
from types import SimpleNamespace

import numpy as np
import rclpy
from action_msgs.msg import GoalStatus
from geometry_msgs.msg import PoseStamped
from nav2_msgs.action import ComputePathToPose
from nav_msgs.msg import OccupancyGrid
from rclpy.action import ActionClient
from rclpy.qos import DurabilityPolicy, QoSProfile
from rclpy.time import Time
from tf2_ros import Buffer, TransformListener, TransformException

from link_sensors import Inputs, ROOT
from footprint_compare import FootprintCheck
from search_map import BODY_SCAN, UNIT, StartEvidence, mapping_copy
from forward_clearance import scan_check
import route_services
from search_course import (FreeSpace, LIVE_MAP, current_grid, distance, length,
                           next_view, offset)


def log(event,**values):
    print(json.dumps(dict(event=event,**values),allow_nan=False),flush=True)


def stamp(msg):
    s=msg.header.stamp
    return s.sec*10**9+s.nanosec


def yaw(q):
    return math.atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z))


def pose(x,y,a):
    msg=PoseStamped()
    msg.header.frame_id='map'
    msg.pose.position.x=float(x)
    msg.pose.position.y=float(y)
    msg.pose.orientation.z=math.sin(.5*a)
    msg.pose.orientation.w=math.cos(.5*a)
    return msg


def forward_probe(maps, home):
    """Measure space newly swept by a straight translation. Never an exploration goal."""
    # No turning, no allowance for blind travel. Reject gaps at the grid edge.
    # The independent 30 cm start/route test still controls the result.
    if abs(home[2]) > .0001:
        return None
    limits=[(FreeSpace(maps[k]), k=='/global_costmap/costmap')
            for k in ('/map', LIVE_MAP, '/global_costmap/costmap')]
    for step in (.85,.55,.40,.35,.30,.25,.20):
        trial=offset(home,home[2],step)
        for space,nav in limits:
            if abs(space.s) > 1e-7 or abs(space.c-1) > 1e-7:
                return None
            i,j=space.index((home[0]+.161,home[1]-.12))
            u,v=space.index((trial[0]+.171,home[1]+.12))
            if not (0 <= i <= u < space.w and 0 <= j <= v < space.h):
                break
            area=space.cells[j:v+1,i:u+1]
            blocked = np.any((area<0)|(area>=99)) if nav else area.any()
            if blocked:
                break
        else:
            return trial
    return None


class Check:
    def __init__(self,node,feeds):
        self.opened=time.time_ns()
        self.node,self.feeds=node,feeds
        self.tf=Buffer()
        self.listener=TransformListener(self.tf,node)
        self.client=ActionClient(node,ComputePathToPose,'/compute_path_to_pose')
        self.maps={}
        self.counts={}
        self.clouds=0
        self.last_cloud=0
        self.services=[]
        self.footprint=FootprintCheck(node)
        self.evidence=StartEvidence(node,self.tf,(ROOT/'sensor_unit').read_text().strip(),self.opened)
        self.front_map=os.environ.get('LIMO_COMPARE_FRONT')=='1'
        comparison=os.environ.get('LIMO_COMPARE_BODY')=='1'
        if comparison and (self.front_map or self.footprint.compare or self.evidence.unit!=UNIT):
            raise RuntimeError('Conflicting mapping comparisons or unknown robot')
        # --compare-body keeps the original SLAM-only experiment. The ordinary
        # check exercises the same filtered SLAM and room map as deployment.
        self.filtered_map=self.evidence.unit==UNIT and not (comparison or self.front_map or self.footprint.compare)
        self.body_map=self.filtered_map or comparison
        self.forward_checks={}
        self.last_mapped=0
        self.range_stats=[]
        from sensor_msgs.msg import PointCloud2, LaserScan
        self.filtered=node.create_publisher(LaserScan,BODY_SCAN,1) if comparison else None
        if self.filtered_map:
            node.create_subscription(LaserScan,BODY_SCAN,self.verify_copy,1)
        self.removed=[]
        self.front=node.create_publisher(LaserScan,'/mapping/front_scan',1) if self.front_map else None
        node.create_subscription(LaserScan,'/scan',self.scanner,1)
        node.create_subscription(PointCloud2,'/depth/low_obstacles',self.cloud,1)
        for t in ('/map',LIVE_MAP,'/global_costmap/costmap'):
            self.counts[t]=0
            node.create_subscription(OccupancyGrid,t,self.receiver(t),
                                     QoSProfile(depth=1,durability=DurabilityPolicy.TRANSIENT_LOCAL))

    def verify_copy(self,msg):
        # Compare by acquisition time. The two DDS subscriptions can deliver
        # in either order. Never interpret unmatched samples as verified.
        original=next((m for m in self.evidence.scans if stamp(m)==stamp(msg)),None)
        if original is None:
            return
        ranges=np.asarray(original.ranges,dtype=float)
        mapped=np.asarray(msg.ranges,dtype=float)
        if (mapped.shape!=ranges.shape or msg.header!=original.header
                or any(getattr(msg,k)!=getattr(original,k) for k in
                       ('angle_min','angle_max','angle_increment','time_increment',
                        'scan_time','range_min','range_max','intensities'))):
            raise RuntimeError('Mapping scan geometry changed')
        changed=(ranges!=mapped)&~(np.isnan(ranges)&np.isnan(mapped))
        angles=original.angle_min+np.flatnonzero(changed)*original.angle_increment
        r=ranges[changed]
        if (not np.isnan(mapped[changed]).all() or not np.isfinite(r).all()
                or np.any((r<original.range_min)|(r>=float(np.float32(.16)))|(np.abs(angles)<=math.radians(120)))
                or np.any(np.abs(.103+r*np.cos(angles))>=.141)
                or np.any(np.abs(r*np.sin(angles))>=.09)):
            raise RuntimeError('Mapping scan changed an unverified endpoint')
        self.removed.append(int(changed.sum()))
        self.last_mapped=stamp(msg)

    def scanner(self,msg):
        self.evidence.observe(msg)
        issue=scan_check(msg)['issue'] or 'front_and_sides_only'
        self.forward_checks[issue]=self.forward_checks.get(issue,0)+1
        if self.filtered is not None:
            out,count=mapping_copy(list(self.evidence.scans))
            if out is not None:
                self.filtered.publish(out)
                self.removed.append(count)
        # Counterfactual map only. Keep the unmodified /scan on the costmap.
        # Excluded rays have no representation and do not clear any space.
        if msg.header.frame_id!='laser_link' or msg.angle_increment<=0:
            raise RuntimeError('Unexpected scanner coordinates')
        theta=msg.angle_min+np.arange(len(msg.ranges))*msg.angle_increment
        ranges=np.asarray(msg.ranges)
        mask=np.abs(theta)<=math.radians(120.)
        near=(ranges>=msg.range_min)&(ranges<.10)&np.isfinite(ranges)
        self.range_stats.append((int(near[mask].sum()),int(near[~mask].sum())))
        if len(self.range_stats)==10:
            log('route_scan',mapping='forward 240 deg' if self.front_map else
                ('filtered room map' if self.filtered_map else 'body comparison' if self.body_map else 'full scan'),
                planner_input='full scan',range_min_m=msg.range_min,
                near_front_rear=self.range_stats)
        if self.front_map:
            indexes=np.flatnonzero(mask)
            a,b=int(indexes[0]),int(indexes[-1])
            front=copy.deepcopy(msg)
            front.angle_min=float(theta[a])
            front.angle_max=float(theta[b])
            front.header.stamp=Time(nanoseconds=stamp(msg)+round(1e9*a*msg.time_increment)).to_msg()
            front.ranges=msg.ranges[a:b+1]
            front.intensities=msg.intensities[a:b+1]
            self.front.publish(front)

    def cloud(self,msg):
        self.evidence.clouds.append(msg)
        if msg.header.frame_id!='base_footprint':
            raise RuntimeError('Unexpected depth obstacle frame')
        self.clouds+=1
        self.last_cloud=stamp(msg)

    def receiver(self,topic):
        def receive(msg):
            FreeSpace(msg)
            self.maps[topic]=msg
            self.counts[topic]+=1
        return receive

    def idle(self):
        for p in self.services:
            if p.poll() is not None and p.returncode:
                raise RuntimeError('Planner process exited '+str(p.args))
        self.feeds.check()
        for topic,types in self.node.get_topic_names_and_types():
            if any(k in types for k in ('geometry_msgs/msg/Twist','geometry_msgs/msg/TwistStamped')) and self.node.count_publishers(topic):
                raise RuntimeError('Unexpected velocity publisher on '+topic)

    def wait(self,test,seconds,label):
        until=time.monotonic()+seconds
        check_at=0
        while time.monotonic()<until:
            rclpy.spin_once(self.node,timeout_sec=.03)
            if time.monotonic()>=check_at:
                self.idle()
                check_at=time.monotonic()+.2
            if test():
                return
        log('route_timeout',stage=label,search=self.evidence.report,inputs=self.feeds.status(),maps=self.counts,clouds=self.clouds,
            action=self.client.server_is_ready(),frames=self.tf.all_frames_as_string())
        raise TimeoutError(label)

    def home(self):
        try:
            frame=self.tf.lookup_transform('map','base_link',Time())
        except TransformException:
            return None
        if not -1_000_000_000<=time.time_ns()-stamp(frame)<1_000_000_000:
            return None
        t=frame.transform
        return t.translation.x,t.translation.y,yaw(t.rotation)

    def ready(self):
        now=time.time_ns()
        return (self.clouds>=3 and 0<=now-self.last_cloud<250_000_000 and self.feeds.fresh()
                and (not self.filtered_map or (len(self.removed)>=3 and 0<=now-self.last_mapped<250_000_000))
                and self.counts[LIVE_MAP]>=2 and self.counts['/global_costmap/costmap']>=2
                and self.counts['/map'] and self.client.server_is_ready()
                and current_grid(stamp(self.maps[LIVE_MAP]),self.opened,now)
                and self.home() is not None)

    def path(self,start,goal,leg):
        req=ComputePathToPose.Goal()
        req.planner_id='GridBased'
        req.use_start=True
        req.start,req.goal=pose(*start),pose(*goal)
        send=self.client.send_goal_async(req)
        self.wait(send.done,4,'planner acknowledgement')
        handle=send.result()
        if not handle.accepted:
            raise RuntimeError('Planner rejected '+leg)
        job=handle.get_result_async()
        self.wait(job.done,5,'planner response')
        reply=job.result()
        path=reply.result.path
        poses=[(p.pose.position.x,p.pose.position.y) for p in path.poses]
        log('nav2_plan',leg=leg,status=reply.status,code=reply.result.error_code,
            detail=reply.result.error_msg,points=len(poses),length_m=round(length(poses),3))
        if reply.status!=GoalStatus.STATUS_SUCCEEDED or reply.result.error_code:
            return []
        if (len(poses)<2 or path.header.frame_id!='map' or not np.isfinite(poses).all()):
            raise RuntimeError('Invalid planner path on '+leg)
        if distance(poses[0],start)>.12 or distance(poses[-1],goal)>.12:
            log('route_miss',leg=leg,start_error_m=distance(poses[0],start),
                goal_error_m=distance(poses[-1],goal))
            return []
        return poses

    def plan(self):
        self.services=route_services.start(front_map=self.front_map,body_map=self.body_map,
                                           filtered=self.filtered_map)
        self.wait(self.ready,32,'fresh SLAM, costmap, registered depth, wheel TF and Nav2')
        self.idle()
        if self.filtered_map:
            publishers=[p.node_name for p in self.node.get_publishers_info_by_topic(BODY_SCAN)]
            receivers=[p.node_name for p in self.node.get_subscriptions_info_by_topic(BODY_SCAN)]
            original=[p.node_name for p in self.node.get_subscriptions_info_by_topic('/scan')]
            log('mapping_route',publishers=publishers,receivers=receivers,raw_receivers=original)
            if (publishers!=['live_map'] or 'slam_toolbox' not in receivers
                    or 'slam_toolbox' in original or 'global_costmap' not in original):
                raise RuntimeError('Unexpected SLAM or costmap sensor route')
        for topic in self.maps:
            names=[p.node_name for p in self.node.get_publishers_info_by_topic(topic)]
            if len(names)!=1:
                raise RuntimeError('Nonexclusive map '+topic+' '+str(names))
        unit=(ROOT/'sensor_unit').read_text().strip()
        comparison=self.footprint.measure(self,unit,log)
        sample = {}
        def have_evidence():
            if not self.ready():
                return False
            sample['home']=self.home()
            sample['view']=self.evidence.view(self.maps[LIVE_MAP],sample['home'],time.time_ns(),
                                              full_scan=not (self.front_map or self.body_map))
            return not self.evidence.report['reason']
        self.wait(have_evidence,7,'paired map and range evidence')
        msg=self.maps[LIVE_MAP]
        home,search=sample['home'],sample['view']
        check=self.evidence.report
        if self.body_map:
            log('body_scan_comparison',removed_per_scan=self.removed,
                original_grid_center=check['before']['center'],raw_obstacle_layer=True)
        log('search_start',**check)
        grid=FreeSpace(msg)
        derived=FreeSpace(search)
        def footprint(item):
            space=FreeSpace(item)
            x,y=space.index(home)
            if not (0<=x<space.w and 0<=y<space.h):
                if item is self.maps['/map']:
                    return dict(center=-1,outside_slam_grid=True)
                raise RuntimeError('Home outside '+item.header.frame_id+' grid')
            p=space.pad
            cells=space.cells[max(y-p,0):y+p+1,max(x-p,0):x+p+1]
            return dict(center=int(space.cells[y,x]),occupied=int((cells==100).sum()),
                        positive_below_100=int(((cells>0)&(cells<100)).sum()),
                        unknown=int((cells<0).sum()),free=int((cells==0).sum()))
        origin_checks={topic:footprint(item) for topic,item in self.maps.items()}
        origin_checks['search']=footprint(search)
        log('start_cells',padded_half_width_m=round(grid.pad*grid.res,3),layers=origin_checks)
        session=SimpleNamespace(map=search,pose=lambda:home,travel=0.,deadline=time.monotonic()+300.)
        goal=next_view(session,[home])
        why=''
        if goal is not None and not grid.clear(home,goal):
            # A planner candidate cannot traverse a corridor the active
            # (unmodified) live map would immediately veto.
            why='Raw departure corridor blocked'
            goal=None
        if goal is None:
            why=why or 'No eligible exploration view'
            if not derived.clear(home,home):
                why='Start margin: {occupied} occupied, {unknown} unknown cells'.format(**check['after'])
            if check['after']['center']>0:
                why='Search map marks start occupied'
            goal=forward_probe(self.maps,home)
            log('forward_probe',goal=goal,checks=['/map',LIVE_MAP,'/global_costmap/costmap'],
                newly_swept_width_m=.24,mission_authorized=False)
        probe_only=bool(why)
        cells=grid.cells
        log('real_map',home=home,maps=self.counts,resolution=grid.res,size=[grid.w,grid.h],
            unknown=int((cells<0).sum()),occupied=int((cells>0).sum()),free=int((cells==0).sum()),
            search_goal=goal if not why else None,planner_probe=goal if why else None,reason=why,
            cloud_count=self.clouds,inputs=self.feeds.status(),motor_access=False)
        out,back=[],[]
        if goal:
            out=self.path(home,goal,'outbound')
            back=self.path(goal,home,'return')
            if not out or not back:
                why=(why+'. ' if why else '')+'No complete round trip from Nav2.'
            elif not why and not all(derived.clear(a,b) for line in (out,back) for a,b in zip(line,line[1:])):
                why='Insufficient route clearance'
        # A map already buffered before the two actions is not a recheck.
        planned_at=time.time_ns()
        self.wait(lambda:all(stamp(self.maps[k])>planned_at for k in self.maps)
                  and have_evidence() and (self.front_map or self.body_map or self.evidence.report['slam_stamp']>planned_at),
                  6,'paired inputs after planning')
        latest=FreeSpace(sample['view'])
        raw_latest=FreeSpace(self.maps[LIVE_MAP])
        if probe_only and goal:
            updated=forward_probe(self.maps,home)
            if not updated or distance(home,updated)<distance(home,goal):
                why+='. Forward probe closed on refresh'
                out,back=[],[]
        if not why and not all(space.clear(home,goal) and all(
                space.clear(a,b) for line in (out,back) for a,b in zip(line,line[1:]))
                for space in (grid,latest,raw_latest)):
            why='Updated search map closed the route'
        log('search_recheck',**self.evidence.report)
        self.idle()
        origin=msg.info.origin
        return dict(unit=unit,footprint_check=comparison,search_check=check,
            search_recheck=self.evidence.report,
            grid=dict(width=grid.w,height=grid.h,resolution=grid.res,
                      origin=[grid.x,grid.y,yaw(origin.orientation)],cells=list(msg.data)),
            home=home,goal=goal,outbound=out,return_path=back,reason=why,stamp_ns=stamp(msg),
            motor_access=False,stationary=True,origin_checks=origin_checks,probe_only=probe_only,
            front_map=self.front_map,body_map=self.body_map,removed_per_scan=self.removed,
            filtered_map=self.filtered_map,forward_checks=self.forward_checks)

    def close(self):
        for p in reversed(self.services):
            if p.poll() is None:
                # rclpy handles TERM through the ROS context. INT can
                # interrupt a Python Future halfway through construction.
                p.send_signal(signal.SIGTERM)
        codes=[]
        for p in self.services:
            try:
                codes.append(p.wait(timeout=7))
            except subprocess.TimeoutExpired:
                # Activation can be waiting on a ROS service during an abort.
                # Reap only our own planner children, then report the failure.
                p.kill()
                codes.append(p.wait(timeout=2))
        log('route_shutdown',codes=codes)
        if any(codes):
            raise RuntimeError('Planner process shutdown failed '+str(codes))


def main():
    if (not Path('/.dockerenv').exists() or any(Path('/dev').glob('tty[A-Z]*')) or
            os.getuid()==0 or os.listdir('/sys/class/net')!=['lo'] or os.getenv('ROS_DOMAIN_ID')!='95'):
        raise RuntimeError('Use the isolated planner container without any serial devices')
    rclpy.init(args=[])
    node=rclpy.create_node('limo_route_check')
    feeds=Inputs(node)
    probe=Check(node,feeds)
    try:
        feeds.start()
        with socket.socket(socket.AF_UNIX) as ctl:
            ctl.settimeout(4)
            ctl.connect(str(ROOT/'request'))
            result=probe.plan()
            payload=json.dumps(result,allow_nan=False,separators=(',',':')).encode()
            ctl.sendall(struct.pack('!I',len(payload))+payload)
            if ctl.recv(1)!=b'P':
                raise RuntimeError('Host did not acknowledge result')
    finally:
        try:
            feeds.close()
            probe.close()
        finally:
            node.destroy_node()
            rclpy.try_shutdown()


if __name__=='__main__':
    main()
