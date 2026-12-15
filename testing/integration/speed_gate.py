"""One mission per process. Clamp fresh smoother commands upstream of the safety mux."""
import math
import os
import time

MIN_MM = 50
MAX_MM = 100
TOPIC = '/mission/forward_limit_mm_s'
INPUT = '/course/smoothed'
APPLIED = '/mission/applied_limit_mm_s'
TURN_MAP = '/mission/turn_map_clear'
MAX_AGE = 200_000_000


def valid(value):
    return type(value) is int and MIN_MM <= value <= MAX_MM


def bounded(msg, cap):
    if (not valid(cap) or not math.isfinite(msg.linear.x) or msg.linear.x < 0
            or not math.isfinite(msg.angular.z) or abs(msg.angular.z) > .300001
            or any((msg.linear.y, msg.linear.z, msg.angular.x, msg.angular.y))):
        raise ValueError('Invalid velocity or speed limit')
    return min(msg.linear.x, cap/1000.), msg.angular.z


class Gate:
    panel_required = False
    direction = None
    map_deadline = map_stamp = 0

    def __init__(self):
        import rclpy
        from std_msgs.msg import UInt16, Bool
        from geometry_msgs.msg import Twist
        from rclpy.qos import QoSProfile, DurabilityPolicy
        self.twist = Twist
        self.integer = UInt16
        self.node = rclpy.create_node('course_speed_gate')
        self.output = self.node.create_publisher(Twist, '/nav/nav2_cmd_vel', 1)
        self.feedback = self.node.create_publisher(UInt16, APPLIED, 1)
        self.latched = False
        self.cap = None
        self.until = 0
        self.last = 0
        self.panel_required = os.getenv('LIMO_STOP_SOURCE')=='limo_touch_stop'
        self.panel_deadline = self.panel_stamp = 0
        self.node.create_subscription(UInt16, TOPIC, self.limit, 1)
        self.node.create_subscription(Twist, INPUT, self.apply, 1)
        if os.getenv('LIMO_ROBOT_LABEL') == 'LM-003520':
            from directional_clearance import CommandClearance
            self.command = (0.,0.)
            self.direction = CommandClearance(self.node,self.check)
            self.node.create_subscription(Bool,TURN_MAP,self.turn_map,1)
        sticky = QoSProfile(depth=1,durability=DurabilityPolicy.TRANSIENT_LOCAL)
        self.node.create_subscription(Bool,'/safety/estop',self.local_stop,1)
        for topic in ('remote_estop','pause'):
            self.node.create_subscription(Bool,'/safety/'+topic,
                                          lambda m:self.stop() if m.data else None,sticky)
        self.node.create_timer(.025,self.check)

    def local_stop(self,msg,info):
        if msg.data:
            self.stop()
        elif self.panel_required and not self.latched:
            stamp=info['source_timestamp']
            age=time.time_ns()-stamp
            writers=self.node.get_publishers_info_by_topic('/safety/estop')
            valid_source=[w.node_name for w in writers]==['limo_touch_stop']
            if not valid_source or not 0<=age<250_000_000 or stamp<=self.panel_stamp:
                if self.cap is not None:
                    self.stop()
                self.panel_deadline=0
                return
            if self.cap is not None and time.monotonic_ns()>=self.panel_deadline:
                self.stop()
                return
            self.panel_stamp=stamp
            self.panel_deadline=time.monotonic_ns()+250_000_000-age

    def stop(self):
        if not self.latched:
            self.latched = True
            self.output.publish(self.twist())
            self.feedback.publish(self.integer(data=0))
            self.node.get_logger().warn('Speed gate stopped until a new session')

    def check(self):
        now=time.monotonic_ns()
        if self.cap is not None and (now>=self.until or self.panel_required and now>=self.panel_deadline):
            self.stop()
        if self.direction is not None and self.cap is not None and not self.latched:
            self.direction_ok(*self.command)
        return not self.latched

    def direction_ok(self,linear,yaw):
        if self.direction is None:
            return True
        issue = self.direction.issue(linear,yaw)
        if yaw and not issue and (time.monotonic_ns()>=self.map_deadline
                or not 0 <= time.time_ns()-self.map_stamp < MAX_AGE
                or [p.node_name for p in self.node.get_publishers_info_by_topic(TURN_MAP)]
                    != ['limo_final_mission']):
            issue = 'missing_or_blocked_turn_map'
        if issue:
            self.stop()
            self.node.get_logger().error(
                f'Directional stop for {linear:.3f} m/s, {yaw:.3f} rad/s. {issue}')
            return False
        return True

    def turn_map(self,msg,info):
        stamp = info['source_timestamp']
        age = time.time_ns()-stamp
        self.map_deadline = 0
        if stamp > self.map_stamp and 0 <= age < MAX_AGE:
            self.map_stamp = stamp
            if msg.data:
                self.map_deadline = time.monotonic_ns()+MAX_AGE-age
        self.check()

    def limit(self, msg, info):
        if not self.check():
            return
        stamp = info['source_timestamp']
        age = time.time_ns()-stamp
        if (not valid(msg.data) or stamp <= self.last or not 0 <= age < MAX_AGE
                or self.panel_required and time.monotonic_ns()>=self.panel_deadline
                or [p.node_name for p in self.node.get_publishers_info_by_topic(TOPIC)] != ['limo_final_mission']):
            self.stop()
            return
        if self.cap != msg.data:
            self.node.get_logger().info(f'Forward cap {msg.data} mm/s')
        self.last = stamp
        self.cap = msg.data
        self.until = time.monotonic_ns()+MAX_AGE-age
        self.feedback.publish(self.integer(data=self.cap))

    def apply(self, msg, info):
        if not self.check() or self.cap is None:
            return
        try:
            if not 0 <= time.time_ns()-info['source_timestamp'] < MAX_AGE:
                raise ValueError('Stale velocity')
            out = self.twist()
            out.linear.x,out.angular.z = bounded(msg,self.cap)
            # Check the final arc after clipping. Nav2 can steer independently
            # of spin actions. Never convert rejected steering into translation.
            if not self.direction_ok(out.linear.x,out.angular.z):
                return
            self.command = (out.linear.x,out.angular.z)
            self.output.publish(out)
        except ValueError:
            self.stop()


if __name__ == '__main__':
    import rclpy
    rclpy.init()
    gate = Gate()
    try:
        rclpy.spin(gate.node)
    except KeyboardInterrupt:
        pass
    finally:
        gate.node.destroy_node()
        rclpy.try_shutdown()
