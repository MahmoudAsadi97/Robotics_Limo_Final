"""Jazzy action client for a commissioned LIMO. Default mode only inspects the ROS graph."""
import argparse
from collections import Counter, deque
import json
import math
from pathlib import Path
from mission_stop import STOP, read_limit
import speed_gate
import signal
import sys
import time

import numpy as np
import rclpy
from action_msgs.msg import GoalStatus
from geometry_msgs.msg import Twist
from nav2_msgs.action import NavigateToPose, Spin
from nav_msgs.msg import OccupancyGrid, Odometry
from lifecycle_msgs.srv import GetState
from rcl_interfaces.srv import GetParameters
from rclpy.action import ActionClient
from rclpy.qos import DurabilityPolicy, QoSProfile, qos_profile_sensor_data
from rclpy.signals import SignalHandlerOptions
from rclpy.time import Time
from sensor_msgs.msg import LaserScan
from std_msgs.msg import Bool, String, UInt16
from tf2_ros import Buffer, TransformListener

from final_course import MAX_RADIUS, distance, run_course
from search_course import (LIVE_MAP, SEARCH_TOPIC, FreeSpace, corridor, current_grid, search_grid, start_search,
                           target_from_instruction, validate_observation)
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'replay'))
from replay_gate import Limits, sector

LIMITS = Limits(**json.loads((Path(__file__).resolve().parents[2]/'PROJECT_RECOVERY/config/safety.example.json').read_text()))
ROUTE = {
    '/cmd_vel_safe': (['cmd_vel_guard'], ['limo_base']),
    '/cmd_vel': (['collision_monitor'], ['cmd_vel_guard']),
    '/cmd_vel_mux': (['twist_mux','cmd_vel_watchdog'], ['collision_monitor','cmd_vel_watchdog']),
    '/cmd_vel_nav': (['controller_server','behavior_server','behavior_server'], ['velocity_smoother']),
    speed_gate.INPUT: (['velocity_smoother'], ['course_speed_gate']),
    '/nav/nav2_cmd_vel': (['course_speed_gate'], ['twist_mux']),
}


def stamp(msg):
    s = msg.header.stamp
    return s.sec*10**9+s.nanosec


def log(event, **details):
    print(json.dumps(dict(event=event, wall_utc_ns=time.time_ns(), **details),allow_nan=False),flush=True)


def rotate(q, vector):
    quat = np.array([q.x,q.y,q.z,q.w])
    if not np.isfinite(quat).all() or abs(np.linalg.norm(quat)-1.) > .005:
        raise ValueError('invalid TF quaternion')
    v = quat[:3]
    return vector + 2*np.cross(v,np.cross(v,vector)+q.w*vector)


class Mission:
    def __init__(self, instruction=None):
        self.instruction = instruction
        self.requested = target_from_instruction(instruction) if instruction is not None else None
        self.node = rclpy.create_node('limo_final_mission')
        self.tf = Buffer()
        self.listener = TransformListener(self.tf,self.node)
        self.spin_action = ActionClient(self.node, Spin, '/spin')
        self.nav_action = ActionClient(self.node, NavigateToPose, '/navigate_to_pose')
        self.guard = self.node.create_client(GetParameters,'/cmd_vel_guard/get_parameters')
        self.lifecycle = self.node.create_client(GetState,'/collision_monitor/get_state')
        self.lifecycle_future = None
        self.lifecycle_time = -math.inf
        self.monitor_active = False
        self.other_motion = -math.inf
        self.limits_ok = False
        self.limit_time = -math.inf
        self.params_future = None
        self.route_ok = False
        self.route_time = -math.inf
        self.latest = {}
        self.map = None
        self.target = None
        self.home = None
        self.travel = 0.
        self.last_xy = None
        self.deadline = math.inf
        self.stop_pub = self.state_pub = None
        self.limit_pub = None
        self.next_limit = 0.
        self.limit_ack = None
        self.node.create_subscription(UInt16,speed_gate.APPLIED,self.applied_limit,1)
        self.pending = None
        self.active = None
        self.armed = False
        self.supervised = False
        self.supervisor_dir = Path('/supervisor')
        self.views = deque(maxlen=32)
        self.latched = QoSProfile(depth=1,durability=DurabilityPolicy.TRANSIENT_LOCAL)
        self.map_opened = self.now()
        self.map_sources_ok = False
        self.scan_verified = None
        self.nav_destination = None
        self.node.create_subscription(OccupancyGrid, LIVE_MAP if self.requested else '/map',
                                      self.on_map, self.latched)
        self.node.create_subscription(LaserScan,'/scan',self.on_scan,qos_profile_sensor_data)
        self.node.create_subscription(Odometry,'/odom',self.odom,qos_profile_sensor_data)
        self.observation_topic = SEARCH_TOPIC if self.requested else '/mission/box_observations'
        self.node.create_subscription(String, self.observation_topic, self.vision, 1)
        for topic in ('/nav/teleop_cmd_vel','/nav/recovery_cmd_vel','/nav/vla_cmd_vel'):
            self.node.create_subscription(Twist,topic,self.other_velocity,1)
        # The gamepad publishes a reliable, volatile Bool once a second.
        self.node.create_subscription(Bool,'/safety/estop',self.local_stop,1)
        for t in ('remote_estop','pause'):
            self.node.create_subscription(Bool,'/safety/'+t,lambda m,key=t:self.stop_status(key,m.data),self.latched)

    def applied_limit(self,msg,info):
        if not self.armed:
            return
        age = (time.time_ns()-info['source_timestamp'])/1e9
        if not speed_gate.valid(msg.data) or not 0 <= age < LIMITS.max_age_s:
            self.latest['gate_fault'] = True
        else:
            self.limit_ack = time.monotonic()-age

    def on_scan(self, msg):
        self.latest['scan'] = msg
        if self.armed:
            reason = self.scan_issue()
            if reason:
                self.latest['scan_fault'] = reason

    def on_map(self, msg):
        if self.requested:
            # Exclude latched grids from before this client and out-of-order deliveries.
            if stamp(msg) <= (stamp(self.map) if self.map is not None else self.map_opened):
                return
            if self.nav_destination is not None and self.armed:
                if not corridor(self,FreeSpace(msg),self.pose(),self.nav_destination):
                    raise RuntimeError('live map closed the active corridor')
        self.map = msg

    def other_velocity(self, msg):
        if any(abs(v) > .001 for v in (msg.linear.x,msg.linear.y,msg.angular.z)):
            self.other_motion=time.monotonic()

    def stop_status(self,key,value):
        self.latest[key]=value
        if value and self.armed: self.latest['stop_during_run']=True

    def local_stop(self, msg, info):
        if msg.data:
            self.stop_status('estop',True)
        # Bool has no header. Age the heartbeat from the DDS writer's clock so a
        # delayed release cannot clear a stop or extend the two-second deadline.
        source_ns=info['source_timestamp']
        age=(time.time_ns()-source_ns)/1e9
        if not 0 <= age < 2 or source_ns <= self.latest.get('estop_source_ns',0):
            return
        self.latest['estop_source_ns']=source_ns
        self.latest['estop_time']=time.monotonic()-age
        self.stop_status('estop',msg.data)

    def odom(self, msg):
        self.latest['odom'] = msg
        p = msg.pose.pose.position
        xy = (p.x,p.y)
        if self.armed and self.last_xy is not None:
            self.travel += distance(xy,self.last_xy)
        self.last_xy = xy

    def vision(self, msg):
        try:
            obs = json.loads(msg.data)
            if not isinstance(obs['stamp_ns'],int) or not obs['frame'] or not isinstance(obs['points'],list):
                raise ValueError('malformed observation')
            if self.requested:
                validate_observation(obs, self.requested)
            self.latest['vision'] = obs
            self.views.append(obs)
        except (ValueError,TypeError,KeyError):
            self.latest.pop('vision',None)
            if self.requested:
                self.views.clear()
                if self.armed:
                    self.latest['bad_observation'] = True

    def now(self):
        return self.node.get_clock().now().nanoseconds

    def fresh(self, ns):
        return 0 <= self.now()-ns <= int(LIMITS.max_age_s*1e9)

    def pose(self):
        tf = self.tf.lookup_transform('map','base_link',Time())
        if not self.fresh(stamp(tf)):
            raise ValueError('localization is stale')
        p,q = tf.transform.translation,tf.transform.rotation
        forward = rotate(q,np.array([1.,0.,0.]))
        if not all(math.isfinite(v) for v in (p.x,p.y)):
            raise ValueError('invalid localization')
        return (p.x,p.y,math.atan2(forward[1],forward[0]))

    def check_route(self):
        if time.monotonic()-self.route_time >= .5:
            self.route_time = time.monotonic()
            self.route_ok = ([p.node_name for p in self.node.get_publishers_info_by_topic(
                speed_gate.APPLIED)] == ['course_speed_gate'])
            if self.requested:
                self.map_sources_ok = all(
                    [pub.node_name for pub in self.node.get_publishers_info_by_topic(topic)] == [name]
                    for topic,name in (('/map','slam_toolbox'), (LIVE_MAP,'live_map')))
            for topic,(pubs,subs) in ROUTE.items():
                actual = self.node.get_publishers_info_by_topic(topic)
                receivers = self.node.get_subscriptions_info_by_topic(topic)
                owners = [x.node_name for x in actual]
                listeners = [x.node_name for x in receivers]
                # Other read-only monitors may subscribe. Exactly one designated base must own the output.
                if (Counter(owners)!=Counter(pubs) or any(listeners.count(n)!=1 for n in subs)
                        or (topic=='/cmd_vel_safe' and Counter(listeners)!=Counter(subs))):
                    self.route_ok = False
        if self.lifecycle_future is not None and self.lifecycle_future.done():
            self.monitor_active=self.lifecycle_future.result().current_state.id==3
            self.lifecycle_future=None
            self.lifecycle_time=time.monotonic()
        if self.lifecycle_future is None and self.lifecycle.service_is_ready() and time.monotonic()-self.lifecycle_time>.5:
            self.lifecycle_future=self.lifecycle.call_async(GetState.Request())
        if self.params_future is not None and self.params_future.done():
            values=self.params_future.result().values
            self.params_future=None
            self.limits_ok=(len(values)==3 and all(v.type==3 for v in values)
                            and 0<values[0].double_value<=LIMITS.speed_cap_m_s
                            and 0<values[1].double_value<=LIMITS.turn_cap_rad_s
                            and 0<values[2].double_value<=.5)
            self.limit_time=time.monotonic()
        if self.params_future is None and self.guard.service_is_ready() and time.monotonic()-self.limit_time > .5:
            self.params_future=self.guard.call_async(GetParameters.Request(names=['max_linear','max_angular','timeout']))

    def scan_issue(self):
        scan=self.latest.get('scan')
        if scan is None or not self.fresh(stamp(scan)) or scan.header.frame_id!=LIMITS.expected_scan_frame:
            return 'missing, misframed or stale LiDAR'
        elif scan is not self.scan_verified:
            fields={k:getattr(scan,k) for k in ('angle_min','angle_max','angle_increment','range_min','range_max')}
            _,reason=sector(dict(fields,frame_id=scan.header.frame_id,ranges_m=list(scan.ranges)),LIMITS,True)
            if reason: return reason
            else: self.scan_verified = scan
        return None

    def issues(self):
        reasons=[]
        self.check_route()
        if self.requested and (self.latest.get('bad_observation') or
                               self.node.count_publishers(self.observation_topic) != 1):
            reasons.append('invalid search observation or nonexclusive source')
        if self.armed and (self.latest.get('gate_fault') or
                (self.limit_ack is None and time.monotonic()-self.arm_time > 1.) or
                (self.limit_ack is not None and time.monotonic()-self.limit_ack>LIMITS.max_age_s)):
            reasons.append('speed gate stopped or acknowledgement stale')
        if self.supervised:
            if (self.supervisor_dir/STOP).exists(): reasons.append('dashboard stop requested')
            try: age=time.time()-(self.supervisor_dir/'heartbeat').stat().st_mtime
            except OSError: age=math.inf
            if not 0<=age<=.6: reasons.append('operator terminal heartbeat lost')
        if not self.monitor_active or time.monotonic()-self.lifecycle_time>2: reasons.append('collision monitor lifecycle is unverified')
        if time.monotonic()-self.other_motion<1.: reasons.append('competing velocity source active')
        if not self.route_ok: reasons.append('exclusive collision-monitor, mux, watchdog and guard route unavailable')
        if not self.limits_ok or time.monotonic()-self.limit_time>2: reasons.append('guard speed/turn limits and timeout unverified')
        if not self.nav_action.server_is_ready() or not self.spin_action.server_is_ready(): reasons.append('Nav2 navigate/spin actions unavailable')
        if self.map is None or self.map.header.frame_id!='map' or not self.map.info.resolution>0 or not self.map.data.count(0):
            reasons.append('room occupancy map unavailable')
        if self.requested:
            if not self.map_sources_ok:
                reasons.append('exclusive online SLAM and live map sources unavailable')
            if self.map is None or not current_grid(stamp(self.map), self.map_opened, self.now()):
                reasons.append('waiting for an updated /map_live grid from this session')
        issue = self.latest.get('scan_fault') or self.scan_issue()
        if issue: reasons.append(issue)
        odom=self.latest.get('odom')
        if odom is None or not self.fresh(stamp(odom)): reasons.append('fresh wheel odometry unavailable')
        elif not all(math.isfinite(v) for v in (odom.pose.pose.position.x,odom.pose.pose.position.y,
                                               odom.twist.twist.linear.x,odom.twist.twist.angular.z)):
            reasons.append('invalid odometry')
        try:
            pose=self.pose()
            if self.home and distance(pose,self.home)>MAX_RADIUS: reasons.append('outside course radius')
        except Exception:
            reasons.append('fresh map to base_link transform unavailable')
        try: self.aligned_view()
        except ValueError as exc: reasons.append(str(exc))
        if (time.monotonic()-self.latest.get('estop_time',-math.inf)>2 or self.latest.get('estop') is not False
                or any(self.latest.get(k) for k in ('remote_estop','pause','stop_during_run'))):
            reasons.append('local stop status unknown or a stop/pause is active')
        if self.travel>8. or time.monotonic()>self.deadline: reasons.append('mission travel/time bound reached')
        return reasons

    def tick(self):
        rclpy.spin_once(self.node,timeout_sec=.01)
        if self.armed:
            # Drain a bounded burst of TF, odometry and image callbacks before
            # expensive graph queries. Stops and scan faults latch on receipt.
            deadline = time.monotonic()+.005
            while time.monotonic()<deadline and not (self.latest.get('scan_fault')
                    or self.latest.get('stop_during_run') or self.latest.get('bad_observation')):
                rclpy.spin_once(self.node,timeout_sec=.001)
            reasons=self.issues()
            if reasons: raise RuntimeError(', '.join(reasons))
            if self.limit_pub is not None and time.monotonic() >= self.next_limit:
                limit = read_limit(self.supervisor_dir) if self.supervised else 80
                self.limit_pub.publish(UInt16(data=limit))
                self.next_limit = time.monotonic()+.04

    def map_points(self, obs):
        t=self.tf.lookup_transform('map',obs['frame'],Time(nanoseconds=obs['rgb_stamp_ns'])).transform
        delta=np.array([t.translation.x,t.translation.y,t.translation.z])
        result=[]
        for point in obs['points']:
            v=np.asarray(point,dtype=float)
            if v.shape!=(3,) or not np.isfinite(v).all() or v[2]<=0: raise ValueError('invalid optical point')
            mapped=delta+rotate(t.rotation,v)
            if not np.isfinite(mapped).all(): raise ValueError('invalid mapped point')
            result.append(tuple(mapped[:2]))
        return result

    def aligned_view(self):
        failure = None
        for obs in reversed(self.views):
            if not self.fresh(obs['stamp_ns']): continue
            if obs.get('error'): raise ValueError(obs['error'])
            if self.requested and not self.fresh(obs['rgb_stamp_ns']):
                raise ValueError('invalid color timestamp')
            try: points=self.map_points(obs)
            except Exception as exc:
                failure = str(exc)[:300]
                # The corresponding TF may still be in the local DDS queue.
                continue
            return (obs['rgb_stamp_ns'] if self.requested else obs['stamp_ns']), points
        if self.armed:
            log('alignment_loss', last_error=failure,
                ages_ms=[(self.now()-v['stamp_ns'])/1e6 for v in list(self.views)[-4:]])
        raise ValueError('fresh registered RGB-D box observation with acquisition-time TF unavailable')

    def observe(self):
        after=self.now()
        frames=[]
        until=time.monotonic()+5.
        while len(frames)<2 and time.monotonic()<until:
            self.tick()
            odom=self.latest['odom'].twist.twist
            if abs(odom.linear.x)>.01 or abs(odom.angular.z)>.03:
                frames.clear(); after=self.now()
                continue
            ts,points=self.aligned_view()
            if ts>after:
                frames.append(points)
                after=ts
        if len(frames)!=2: raise TimeoutError('no pair of fresh stationary detections')
        return frames

    def state(self,name,**details):
        if name=='home_saved': self.home=details['pose']
        if name=='confirming_target': self.target=details['target_xy']
        log(name,**details)
        if self.state_pub:
            label = name if name != 'stationary_check' else f"Stationary check · {details['remaining_s']} s"
            self.state_pub.publish(String(data=label))

    def stationary_tick(self):
        if not self.armed:
            raise RuntimeError('stationary phase requires an approved mission')
        self.tick()
        twist = self.latest['odom'].twist.twist
        if abs(twist.linear.x) > .01 or abs(twist.angular.z) > .03 or self.travel - self.stationary_start_travel > .03:
            raise RuntimeError('unexpected motion during stationary check')
        if not any(r.node_name == 'twist_mux'
                   for r in self.node.get_subscriptions_info_by_topic('/safety/remote_estop')):
            raise RuntimeError('remote stop disconnected during stationary check')

    def action(self,client,goal,timeout,watch_target=False):
        self.tick()
        start=time.monotonic()
        accepted=client.send_goal_async(goal)
        self.pending=accepted
        while not accepted.done():
            self.tick()
            if time.monotonic()-start>3: raise TimeoutError('Nav2 acceptance timed out')
        self.active=accepted.result()
        self.pending=None
        if not self.active.accepted: raise RuntimeError('Nav2 rejected goal')
        result=self.active.get_result_async()
        while not result.done():
            self.tick()
            if time.monotonic()-start>timeout: raise TimeoutError('Nav2 action timed out')
            if watch_target:
                _,points=self.aligned_view()
                if ((self.requested and len(points) != 1) or
                        sum(distance(p,self.target)<=.20 for p in points)!=1):
                    raise ValueError('approach lost its selected target')
        if result.result().status!=GoalStatus.STATUS_SUCCEEDED or getattr(result.result().result,'error_code',0):
            raise RuntimeError('Nav2 action unsuccessful')
        self.active=None
        completed=self.now()
        deadline=time.monotonic()+2.
        while time.monotonic()<deadline:
            self.tick()
            odom=self.latest['odom']
            twist=odom.twist.twist
            tf=self.tf.lookup_transform('map','base_link',Time())
            if (stamp(odom)>completed and stamp(tf)>completed and abs(twist.linear.x)<.01
                    and abs(twist.angular.z)<.03):
                break
        else: raise TimeoutError('motion ended without a fresh settled pose')

    def spin(self,angle):
        goal=Spin.Goal(target_yaw=angle)
        goal.time_allowance.sec=20
        self.action(self.spin_action,goal,20)

    def known_goal(self,x,y):
        grid=search_grid(self) if self.requested else self.map
        info=grid.info
        q=info.origin.orientation
        axis=rotate(q,np.array([1.,0.,0.]))
        heading=math.atan2(axis[1],axis[0])
        dx,dy=x-info.origin.position.x,y-info.origin.position.y
        col=math.floor((dx*math.cos(heading)+dy*math.sin(heading))/info.resolution)
        row=math.floor((-dx*math.sin(heading)+dy*math.cos(heading))/info.resolution)
        return (0<=col<info.width and 0<=row<info.height and
                len(grid.data)==info.width*info.height and grid.data[row*info.width+col]==0)

    def navigate(self,pose,watch_target=None):
        if not self.known_goal(*pose[:2]): raise ValueError('navigation goal outside known free map')
        goal=NavigateToPose.Goal()
        p=goal.pose
        p.header.frame_id='map'
        p.header.stamp=self.node.get_clock().now().to_msg()
        p.pose.position.x,p.pose.position.y=pose[:2]
        p.pose.orientation.z,p.pose.orientation.w=math.sin(pose[2]/2),math.cos(pose[2]/2)
        if watch_target is None:
            watch_target = pose != self.home
        if self.requested:
            self.nav_destination = pose
        try:
            self.action(self.nav_action, goal, 65, watch_target=watch_target)
            if self.requested:
                # A changed viewpoint must be incorporated before selecting another leg.
                arrived = self.now()
                limit = time.monotonic()+6.
                while stamp(self.map) <= arrived:
                    self.tick()
                    if time.monotonic() > limit:
                        raise TimeoutError('no live map update after arrival')
        finally:
            self.nav_destination = None

    def fail_stop(self):
        if self.stop_pub:
            self.stop_pub.publish(Bool(data=True))
        cancel=None
        end=time.monotonic()+2.
        while time.monotonic()<end:
            rclpy.spin_once(self.node,timeout_sec=.03)
            if self.pending and self.pending.done():
                self.active=self.pending.result()
                self.pending=None
            if self.active and self.active.accepted and cancel is None:
                cancel=self.active.cancel_goal_async()
            if cancel and cancel.done():
                break
        ack=bool(cancel and cancel.done() and cancel.result().goals_canceling)
        log('stopped',remote_estop_requested=True,action_cancel_acknowledged=ack)


    def run(self,execute):
        until=time.monotonic()+3.
        while time.monotonic()<until:
            self.tick()
            self.check_route()
        reasons=self.issues()
        log('readiness', issues=reasons, graph_ready=not reasons,
            physical_stop_and_watchdog='requires measured chassis commissioning and local supervision')
        if reasons: return 2
        if not execute: return 0
        self.supervised=True
        if not sys.stdin.isatty(): raise ValueError('supervised terminal required')
        task = ('After a 10 s stationary check, automatically search for '+self.requested+' from home and up to three additional viewpoints, then return.'
                if self.requested else 'Signed turns -180/+180, then approach and return.')
        print('Verify the measured independent stop, downstream command-loss stop, exclusive command ownership, clear area and local supervision.', task,
              '0.65 m stand-off, 3 m radius, 8 m total, 180 s. Enter SUPERVISED RUN only for this approved motion trial.',flush=True)
        if input().strip()!='SUPERVISED RUN': return 2
        # The operator may have spent time reading. Drain queued messages and recheck.
        until=time.monotonic()+1.
        while time.monotonic()<until: self.tick()
        reasons=self.issues()
        if reasons: raise RuntimeError(', '.join(reasons))
        return self.execute_approved()

    def execute_approved(self):
        if self.limit_pub is None:
            self.limit_pub=self.node.create_publisher(UInt16,speed_gate.TOPIC,1)
        self.stop_pub=self.node.create_publisher(Bool,'/safety/remote_estop',self.latched)
        self.state_pub=self.node.create_publisher(String,'/mission/state',1)
        receivers=self.node.get_subscriptions_info_by_topic('/safety/remote_estop')
        if not any(r.node_name=='twist_mux' for r in receivers): raise RuntimeError('remote stop is disconnected from the mux')
        if not self.known_goal(*self.pose()[:2]): raise ValueError('home is outside known free map')
        odom=self.latest['odom'].twist.twist
        if abs(odom.linear.x)>.01 or abs(odom.angular.z)>.03: raise ValueError('chassis moving before start')
        self.stationary_start_travel = self.travel
        self.limit_ack = None
        self.arm_time = time.monotonic()
        self.armed=True
        self.deadline=time.monotonic()+180
        try:
            if self.requested:
                outcome = start_search(self, self.instruction)
            else:
                run_course(self)
                outcome = 'found'
        except BaseException:
            self.armed=False
            self.fail_stop()
            raise
        self.armed=False
        self.limit_pub.publish(UInt16(data=0))
        return 0 if outcome == 'found' else 3


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('mode', choices=['check','mission'], default='check', nargs='?')
    parser.add_argument('--instruction')
    args=parser.parse_args()
    rclpy.init(signal_handler_options=SignalHandlerOptions.NO)
    def interrupted(*unused):
        raise KeyboardInterrupt()
    for sig in (signal.SIGTERM,signal.SIGHUP): signal.signal(sig,interrupted)
    mission=Mission(args.instruction)
    try: return mission.run(args.mode=='mission')
    finally:
        mission.node.destroy_node()
        rclpy.shutdown()


if __name__=='__main__':
    sys.exit(main())
