"""Jazzy supervisor for a single approved real mission. No fake inputs or fallback."""
from collections import Counter
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

from chassis_nodes import commands
import directional_clearance as direction
from final_mission import Mission, ROUTE, SignalHandlerOptions, log, rclpy, speed_gate
from geometry_msgs.msg import Twist
from mission_stop import STOP
from search_map import BODY_SCAN, UNIT, StartEvidence, stamp
from search_course import FreeSpace, corridor, current_grid
from rcl_interfaces.srv import GetParameters
from rclpy.time import Time
from sensor_msgs.msg import CameraInfo, Image, LaserScan, PointCloud2
from rclpy.qos import qos_profile_sensor_data
from std_msgs.msg import Bool, UInt16

CONTROL=Path('/supervisor')
OTHER_INPUTS=('/nav/teleop_cmd_vel','/nav/recovery_cmd_vel','/nav/vla_cmd_vel')


def lease():
    if (CONTROL/STOP).exists() or not 0 <= time.time()-(CONTROL/'heartbeat').stat().st_mtime < .6:
        raise RuntimeError('Supervisor stopped or disconnected')


class Physical(Mission):
    def __init__(self,approval):
        super().__init__('find '+approval['target'])
        self.supervised=True
        self.stop_node=approval['stop_node']
        self.children=[]
        self.halt=None
        self.driving=False
        self.next_graph_check=0.
        self.zero_stamp=0
        self.watchdog=self.node.create_client(GetParameters,'/cmd_vel_watchdog/get_parameters')
        self.watchdog_future=None
        self.watchdog_request=0.
        self.watchdog_verified=None
        self.zero_probe=self.node.create_subscription(Twist,'/cmd_vel_safe',self.check_zero,1)
        self.depth_stamp=0
        self.mapping_stamp=0
        self.filtered_map=approval['unit']==UNIT
        self.directional_map=self.filtered_map
        self.next_turn_map=0.
        self.pair=None
        self.pairs=None
        self.turning=False
        if self.filtered_map:
            self.pairs=direction.Pairs()
            self.turn_map_pub=self.node.create_publisher(Bool,speed_gate.TURN_MAP,1)
            self.node.create_subscription(CameraInfo,direction.INFO,self.pairs.info,qos_profile_sensor_data)
            self.node.create_subscription(Image,direction.DEPTH,self.pairs.depth,qos_profile_sensor_data)
            self.node.create_subscription(LaserScan,BODY_SCAN,self.mapping_scan,1)
        self.returned_outcome=None
        self.evidence=StartEvidence(self.node,self.tf,approval['unit'],self.map_opened)
        self.node.create_subscription(PointCloud2,'/depth/low_obstacles',self.depth,1)

    def state(self,name,**details):
        super().state(name,**details)
        if name=='returned_home':
            self.returned_outcome=details['outcome']

    def mapping_scan(self,msg):
        if msg.header.frame_id!='laser_link' or stamp(msg)<=self.mapping_stamp:
            self.halt='Invalid mapping scan frame or timestamp'
            return
        self.mapping_stamp=stamp(msg)

    def mapping_ready(self, *, require_navigation=False):
        if not self.filtered_map:
            return True
        if self.sources(BODY_SCAN)!=['live_map'] or not self.fresh(self.mapping_stamp):
            return False
        raw={p.node_name for p in self.node.get_subscriptions_info_by_topic('/scan')}
        mapped={p.node_name for p in self.node.get_subscriptions_info_by_topic(BODY_SCAN)}
        if ('slam_toolbox' in raw or not {'live_map','collision_monitor','limo_final_mission','course_speed_gate'}<=raw
                or mapped - {'limo_final_mission','slam_toolbox'}):
            return False
        for topic in (direction.INFO,direction.DEPTH):
            listeners={p.node_name for p in self.node.get_subscriptions_info_by_topic(topic)}
            if self.node.count_publishers(topic)!=1 or not {'limo_final_mission','course_speed_gate'}<=listeners:
                return False
        return (not (self.armed or require_navigation) or ('slam_toolbox' in mapped
                and {'local_costmap','global_costmap'}<=raw))

    def depth(self,msg):
        if msg.header.frame_id!='base_footprint':
            self.halt='Incorrect depth obstacle frame'
            return
        self.depth_stamp=msg.header.stamp.sec*10**9+msg.header.stamp.nanosec
        self.evidence.clouds.append(msg)
        if self.armed and not self.fresh(self.depth_stamp):
            self.halt='Stale depth obstacle cloud'

    def check_zero(self, msg, info):
        if any((msg.linear.x,msg.linear.y,msg.linear.z,msg.angular.x,msg.angular.y,msg.angular.z)):
            self.halt='Unexpected command before chassis startup'
        elif self.fresh(info['source_timestamp']):
            self.zero_stamp=info['source_timestamp']

    def watchdog_ready(self):
        now=time.monotonic()
        if self.watchdog_future is not None and self.watchdog_future.done():
            values=self.watchdog_future.result().values
            self.watchdog_future=None
            if len(values)!=1 or values[0].type!=3 or not 0 < values[0].double_value <= .5:
                raise RuntimeError('Invalid velocity watchdog timeout')
            self.watchdog_verified=self.watchdog_request
        if (self.watchdog_future is None and now-self.watchdog_request>=.5
                and self.watchdog.service_is_ready()):
            self.watchdog_request=now
            self.watchdog_future=self.watchdog.call_async(GetParameters.Request(names=['timeout']))
        return self.watchdog_verified is not None and now-self.watchdog_verified<2.

    def stop_status(self,key,value):
        super().stop_status(key,value)
        if value:
            self.halt='Stop or pause received on '+key

    def on_scan(self,msg):
        if self.pairs is not None:
            self.pair=self.pairs.scan(msg)
        super().on_scan(msg)
        self.evidence.observe(msg)
        issue=self.scan_issue()
        if issue and not (self.pairs is not None and not self.driving and not self.children
                          and issue in ('waiting_for_depth','unsynchronized_depth')):
            self.halt='Sensor veto: '+str(issue)

    def scan_issue(self):
        if self.pairs is None:
            return super().scan_issue()
        return direction.veto(self.pair,.1,.3 if self.turning else 0.,self.now())

    def turn_issue(self):
        if self.pairs is None:
            return super().scan_issue()
        reason=direction.veto(self.pair,0.,.3,self.now()) or super().scan_issue()
        if reason:
            return reason
        here=self.pose()
        if (self.map is None or not current_grid(stamp(self.map),self.map_opened,self.now())
                or not FreeSpace(self.map).clear(here,here)):
            return 'unknown_or_occupied_turn_area'
        return None

    def spin(self,angle):
        issue=self.turn_issue()
        if issue:
            self.state('operator_handoff',reason=issue)
            raise RuntimeError('Cannot turn. '+issue)
        self.turning=True
        try:
            super().spin(angle)
        finally:
            self.turning=False

    def search_view(self,raw):
        # A stationary start diagnosis never clears a patch for later travel.
        # on_map continues to check the original grid during active navigation.
        if self.nav_destination is not None or self.travel > .001 or self.halt:
            self.evidence.report={'reason':'Stationary start check unavailable'}
            return raw
        odom=self.latest.get('odom')
        if odom is None or not self.fresh(odom.header.stamp.sec*10**9+odom.header.stamp.nanosec):
            self.evidence.report={'reason':'Missing fresh wheel feedback'}
            return raw
        twist=odom.twist.twist
        if any(v != 0. for v in (twist.linear.x,twist.linear.y,twist.angular.z)):
            self.evidence.report={'reason':'Base is moving'}
            return raw
        result=self.evidence.view(raw,self.pose(),self.now())
        if not self.evidence.report['reason']:
            log('search_start',**self.evidence.report)
        return result

    def check_live(self):
        lease()
        if self.halt:
            raise RuntimeError(self.halt)
        if self.latest.get('estop') is not False or time.monotonic()-self.latest.get('estop_time',0.)>=.25:
            raise RuntimeError('Local stop heartbeat lost')
        if any(p.poll() is not None for p in self.children):
            raise RuntimeError('Physical service exited unexpectedly')
        if self.driving and not self.watchdog_ready():
            raise RuntimeError('Velocity watchdog timeout verification expired')
        if self.armed and not self.fresh(self.depth_stamp):
            raise RuntimeError('Depth obstacle cloud lost or stale')
        if time.monotonic()>=self.next_graph_check:
            self.next_graph_check=time.monotonic()+.2
            if self.driving and not self.mapping_ready():
                raise RuntimeError('Mapping scan or raw obstacle routing lost')
            if self.sources('/safety/estop') != [self.stop_node]:
                raise RuntimeError('Local stop publisher missing or changed')
            if any(self.sources(topic) for topic in OTHER_INPUTS):
                raise RuntimeError('Competing command source connected to mux')
            if self.driving and self.sources('/depth/low_obstacles')!=['depth_obstacles']:
                raise RuntimeError('Depth obstacle source changed')
            if any(not self.tf.can_transform('base_link',f,Time()) for f in
                   ('laser_link','camera_color_optical_frame','base_footprint')):
                raise RuntimeError('Missing commissioned sensor transforms')
            if self.driving and self.sources(speed_gate.TOPIC) not in ([], ['limo_final_mission']):
                raise RuntimeError('Competing mission publisher')

    def sources(self,name):
        return [p.node_name for p in self.node.get_publishers_info_by_topic(name)]

    def tick(self):
        self.check_live()
        super().tick()
        if self.armed and self.directional_map and time.monotonic()>=self.next_turn_map:
            self.turn_map_pub.publish(Bool(data=self.turn_issue() is None))
            self.next_turn_map=time.monotonic()+.04

    def startup_issues(self, probe=True):
        issues=[]
        if self.directional_map:
            listeners=self.node.get_subscriptions_info_by_topic(speed_gate.TURN_MAP)
            if (self.sources(speed_gate.TURN_MAP)!=['limo_final_mission'] or
                    [p.node_name for p in listeners]!=['course_speed_gate']):
                issues.append('Missing or nonexclusive turn clearance route')
        if not self.mapping_ready():
            issues.append('Missing mapping scan or incorrect raw obstacle routing')
        for topic,(pubs,subs) in ROUTE.items():
            listeners=[p.node_name for p in self.node.get_subscriptions_info_by_topic(topic)]
            senders=self.sources(topic)
            if Counter(senders)!=Counter(pubs):
                issues.append(f'{topic} publishers {senders}, expected {pubs}')
            if topic=='/cmd_vel_safe':
                if listeners!=(['limo_final_mission'] if probe else []):
                    raise RuntimeError(f'Unexpected guard output subscribers {listeners}')
            elif any(listeners.count(n)!=1 for n in subs):
                issues.append(f'{topic} subscribers {listeners}, required {subs}')
        if self.sources('/depth/low_obstacles')!=['depth_obstacles'] or not self.fresh(self.depth_stamp):
            issues.append('Missing, stale or nonexclusive depth obstacle cloud')
        if not self.monitor_active or time.monotonic()-self.lifecycle_time>=2:
            issues.append('Collision monitor activation unverified')
        if not self.limits_ok or time.monotonic()-self.limit_time>=2:
            issues.append('Velocity guard parameters unverified')
        if not self.watchdog_ready():
            issues.append('Velocity watchdog parameters unverified')
        if self.sources(speed_gate.TOPIC) or self.sources('/odom') or time.monotonic()-self.other_motion<1.:
            raise RuntimeError('Unexpected command or odometry source before chassis startup')
        if self.sources(speed_gate.APPLIED)!=['course_speed_gate']:
            issues.append('Speed gate feedback publisher missing or nonexclusive')
        if self.sources(self.observation_topic)!=['limo_course_sensor_export']:
            issues.append('Search observation source missing or nonexclusive')
        scan_issue=self.scan_issue()
        if scan_issue:
            issues.append(scan_issue)
        if not self.fresh(self.zero_stamp):
            issues.append('No fresh guard zero')
        self.check_live()
        return issues

    def release_probe(self):
        # Discovery can retain our own subscription briefly after destruction.
        # Do not open the UART until the graph is empty and the last zero is fresh.
        if not self.node.destroy_subscription(self.zero_probe):
            raise RuntimeError('Cannot release guard observation subscription')
        until=time.monotonic()+.2
        while True:
            self.check_live()
            listeners=[p.node_name for p in self.node.get_subscriptions_info_by_topic('/cmd_vel_safe')]
            if not listeners:
                break
            if listeners!=['limo_final_mission'] or time.monotonic()>=until or not self.fresh(self.zero_stamp):
                raise RuntimeError(f'Guard output still in use by {listeners}')
            rclpy.spin_once(self.node,timeout_sec=.005)
        self.next_graph_check=0.
        issues=self.startup_issues(probe=False)
        if issues:
            raise RuntimeError('Physical handoff failed. '+', '.join(issues))

    def start_services(self):
        # Discovery occurs before any velocity publisher or serial driver starts.
        end=time.monotonic()+3
        while time.monotonic()<end:
            lease()
            rclpy.spin_once(self.node,timeout_sec=.02)
            if self.halt:
                raise RuntimeError(self.halt)
        self.check_live()
        if (any(self.sources(t) for t in (*ROUTE,'/odom','/map','/map_live',speed_gate.TOPIC))
                or self.node.count_subscribers('/cmd_vel_safe')!=1 or self.scan_issue()
                or self.latest.get('estop') is not False):
            raise RuntimeError('Physical graph occupied, no stop heartbeat or invalid scan')
        guard,base=commands('ttyTHS0','/course/guard.yaml')
        self.children.append(subprocess.Popen(guard))
        self.children.append(subprocess.Popen(['ros2','launch',str(Path(__file__).with_name('final_navigation.launch.py'))]))
        end=time.monotonic()+28
        report=time.monotonic()
        issues=['No readiness sample']
        while time.monotonic()<end:
            self.tick()
            self.check_route()
            issues=self.startup_issues()
            if not issues:
                break
            if time.monotonic()>=report:
                log('waiting_before_driver',issues=issues)
                report=time.monotonic()+1
        else:
            raise TimeoutError('Blocked before driver startup. '+', '.join(issues))
        self.release_probe()
        if self.node.count_subscribers('/cmd_vel_safe') or not self.fresh(self.zero_stamp):
            raise RuntimeError('Unexpected base subscriber or stale guard zero')
        log('physical_driver_start',port='ttyTHS0')
        self.children.append(subprocess.Popen(base))
        self.driving=True
        end=time.monotonic()+30
        report=time.monotonic()
        while time.monotonic()<end:
            self.tick()
            issues=self.issues()
            if not self.mapping_ready(require_navigation=True):
                issues.append('SLAM or raw costmap scan routing incomplete')
            if not self.fresh(self.depth_stamp):
                issues.append('Missing fresh /depth/low_obstacles cloud')
            if time.monotonic()>=report:
                log('physical_readiness',issues=issues)
                report=time.monotonic()+1
            if not issues:
                self.check_live()
                pose=self.pose()
                start=self.search_view(self.map)
                if self.evidence.report.get('reason'):
                    # ROS can deliver /map_live before its virtual obstacles.
                    # Wait for the matched frame within the startup deadline.
                    issues.append(self.evidence.report['reason'])
                    continue
                if not corridor(self,FreeSpace(start),pose,pose):
                    raise RuntimeError('Insufficient start clearance '+str(self.evidence.report.get('after')))
                if not corridor(self,FreeSpace(self.map),pose,pose):
                    raise RuntimeError('Uncorrected live corridor would veto departure')
                return self.execute_approved()
        raise TimeoutError('Physical readiness failed: '+', '.join(issues))

    def close(self):
        self.armed=False
        stationary=False
        if self.limit_pub:
            self.limit_pub.publish(UInt16(data=0))
        if self.stop_pub:
            self.stop_pub.publish(Bool(data=True))
        # Keep the guard and driver running during controlled shutdown.
        if self.driving:
            until=time.monotonic()+2.
            received=0
            last=None
            while time.monotonic()<until:
                try:
                    rclpy.spin_once(self.node,timeout_sec=.02)
                except Exception as exc:
                    log('shutdown_callback_error',detail=str(exc))
                odom=self.latest.get('odom')
                if odom is not None and odom is not last:
                    last=odom
                    t=odom.twist.twist
                    received=received+1 if (abs(t.linear.x)<.01 and abs(t.linear.y)<.01
                                             and abs(t.angular.z)<.03) else 0
            if last is not None:
                stamp=last.header.stamp
                stationary=received>=2 and self.fresh(stamp.sec*10**9+stamp.nanosec)
            log('final_wheel_feedback',stationary_samples=received,stationary=stationary)
        for child in reversed(self.children):
            if child.poll() is None:
                child.send_signal(signal.SIGINT)
                try:
                    child.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    child.terminate()
                    child.wait(timeout=2)
        if self.driving and not stationary:
            raise RuntimeError('Final wheel stop unconfirmed. Verify physical stop locally.')


def main():
    if (os.getuid()==0 or not Path('/.dockerenv').exists() or not Path('/dev/ttyTHS0').is_char_device()
            or os.environ.get('ROS_DOMAIN_ID')!='93' or os.environ.get('ROS_LOCALHOST_ONLY')!='1'):
        raise RuntimeError('Expected attended physical container')
    lease()
    approval=json.loads((CONTROL/'approval.json').read_text())
    if approval.get('approved') is not True or not 0 <= time.time_ns()-approval['approved_ns']<15_000_000_000:
        raise RuntimeError('Missing or expired local approval')
    if (not approval.get('unit') or approval['unit']!=os.environ.get('LIMO_ROBOT_LABEL')
            or not approval.get('stop_node') or approval['stop_node']!=os.environ.get('LIMO_STOP_SOURCE')):
        raise RuntimeError('Local approval differs from the robot or stop publisher in this session')
    def cancel(*unused):
        raise KeyboardInterrupt
    for sig in (signal.SIGHUP,signal.SIGTERM,signal.SIGINT):
        signal.signal(sig,cancel)
    rclpy.init(args=[],signal_handler_options=SignalHandlerOptions.NO)
    mission=Physical(approval)
    try:
        code=mission.start_services()
        outcome=mission.returned_outcome
        allowed={0:('found',),3:('not_found','outside_course','insufficient_return_budget')}
        if outcome not in allowed.get(code,()) or not mission.driving:
            raise RuntimeError('No verified home arrival for the reported search outcome')
    except BaseException as exc:
        log('physical_fault',detail=str(exc) or type(exc).__name__,automatic_retry=False)
        raise
    finally:
        try:
            mission.close()
        finally:
            mission.node.destroy_node()
            rclpy.shutdown()
    # close() raises if final wheel feedback does not confirm rest.
    log('mission_finished',outcome=outcome,returned_home=True,stationary=True)
    return code


if __name__=='__main__':
    sys.exit(main())
