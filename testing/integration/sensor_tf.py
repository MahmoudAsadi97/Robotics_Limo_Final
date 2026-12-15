"""Validate sensor mounts and retain the camera driver's own optical chain."""
import hashlib
import json
import math
import os
from pathlib import Path
import time

PROFILE_DIR = Path(__file__).resolve().parent/'mounts'
COLOR = 'camera_color_optical_frame'
LASER = 'laser_link'
LINKS = {'base_footprint': ('base_link', [0.,0.,-.15,0.,0.,0.,1.]),
         LASER: ('base_link', [.103,0.,-.034,0.,0.,0.,1.])}


def profile(unit):
    if unit != 'LM-003520':
        raise ValueError('No measured sensor pair for '+unit)
    row = json.loads((PROFILE_DIR/(unit+'.json')).read_text())
    if row['unit'] != unit:
        raise ValueError('Sensor profile and robot differ')
    return row


def checked_unit(unit):
    row = profile(unit)
    if Path('/sys/bus/usb/devices/1-3.2/serial').read_text().strip() != row['camera_serial']:
        raise RuntimeError('Unexpected camera serial. Measure this camera mount separately.')
    return row['unit']


def serial_issues(unit,lines):
    """Require one distinct serial per driver in this launcher's private log."""
    config=profile(unit)
    issues=[]
    for label,marker in (('lidar','Serial: '),('camera','Serial number: ')):
        observed={row.rsplit(marker,1)[1].strip() for row in lines if marker in row}
        if observed!={config[label+'_serial']}:
            issues.append('Missing or conflicting '+label+' hardware serial')
    return issues


def mount_digest(config):
    payload=json.dumps([LINKS,config],sort_keys=True,separators=(',',':'),allow_nan=False)
    return hashlib.sha256(payload.encode()).hexdigest()


def verify_mount_mode(config):
    domain=os.getenv('ROS_DOMAIN_ID')
    enabled=os.getenv('LIMO_LIVE_OBSERVATIONS')=='enabled'
    expected=os.getenv('LIMO_MOUNT_DIGEST')
    if domain not in ('93','94'):
        raise RuntimeError('Unexpected sensor domain')
    if enabled or expected:
        if (domain!='93' or os.getenv('LIMO_EXPORT_MODE')!='live'
                or expected!=mount_digest(config)):
            raise RuntimeError('Live observations require the reviewed mount calibration')
    return enabled


def pose(msg):
    t,q = msg.transform.translation,msg.transform.rotation
    return [t.x,t.y,t.z,q.x,q.y,q.z,q.w]


def same(a,b):
    # Quaternions differing only in sign describe the same rotation.
    return (len(a)==len(b)==7 and math.dist(a[:3],b[:3]) < 1e-5
            and min(math.dist(a[3:],b[3:]),math.dist(a[3:],[-q for q in b[3:]]))<1e-5)


def message(node,parent,child,values):
    from geometry_msgs.msg import TransformStamped
    if not all(map(math.isfinite,values)) or abs(math.hypot(*values[3:])-1.)>1e-5:
        raise ValueError('Invalid rotation or translation for '+child)
    msg = TransformStamped()
    msg.header.stamp = node.get_clock().now().to_msg()
    msg.header.frame_id, msg.child_frame_id = parent,child
    t,q = msg.transform.translation,msg.transform.rotation
    t.x,t.y,t.z,q.x,q.y,q.z,q.w = values
    return msg


class MountCheck:
    def __init__(self,node,unit):
        from tf2_ros import Buffer, TransformListener, StaticTransformBroadcaster
        from tf2_msgs.msg import TFMessage
        from rclpy.qos import QoSProfile, DurabilityPolicy, qos_profile_sensor_data
        self.config = profile(unit)
        self.live = verify_mount_mode(self.config)
        self.digest = mount_digest(self.config)
        self.node = node
        self.tf = Buffer()
        self.listener = TransformListener(self.tf,node)
        self.sent = False
        self.received = set()
        self.samples = {}
        self.good = {}
        self.static = dict(LINKS, camera_link=('base_footprint',self.config['camera_link']))
        self.driver = {child:(row[0],row[1:]) for child,row in self.config['driver'].items()}
        self.expected = {**self.driver,**self.static}
        node.create_subscription(TFMessage,'/tf_static',self.fixed,
                                 QoSProfile(depth=30,durability=DurabilityPolicy.TRANSIENT_LOCAL))
        node.create_subscription(TFMessage,'/tf',self.dynamic,qos_profile_sensor_data)
        self.publisher = StaticTransformBroadcaster(node)

    def dynamic(self,msg):
        if any(t.child_frame_id in self.expected for t in msg.transforms):
            raise RuntimeError('Moving TF publisher conflicts with a fixed sensor frame')

    def fixed(self,msg):
        for t in msg.transforms:
            child = t.child_frame_id
            if child not in self.expected:
                continue
            parent,values = self.expected[child]
            if ((not self.sent and child in self.static)
                    or t.header.frame_id!=parent or not same(pose(t),values)):
                raise RuntimeError('Conflicting or changed transform for '+child)
            self.received.add(child)
        if not self.sent and self.driver.keys() <= self.received:
            frames = [message(self.node,parent,child,p) for child,(parent,p) in self.static.items()]
            self.sent = True
            self.publisher.sendTransform(frames)
            print(json.dumps(dict(event='mount_tf',unit=self.config['unit'],static=self.static,
                                  driver=self.driver,mount_sha256=self.digest,
                                  absolute_mount_verified=self.live)),flush=True)

    def sample(self,topic,msg):
        from rclpy.time import Time
        from tf2_ros import TransformException
        source = LASER if topic=='/scan' else COLOR
        if msg.header.frame_id != source:
            raise ValueError('Wrong source frame for '+topic)
        stamp = Time.from_msg(msg.header.stamp)
        if not self.expected.keys() <= self.received or not 0<=time.time_ns()-stamp.nanoseconds<=250000000:
            return
        try:
            link = pose(self.tf.lookup_transform('base_link',source,stamp))
            floor = pose(self.tf.lookup_transform('base_footprint',source,stamp))
        except TransformException:
            return
        expected = [.103,0.,.116,0.,0.,0.,1.] if source==LASER else self.config['color_optical']
        if not same(floor,expected) or not same(link,[*expected[:2],expected[2]-.15,*expected[3:]]):
            raise RuntimeError('Transform composition failed for '+source)
        self.samples[topic] = stamp.nanoseconds
        self.good[topic] = self.good.get(topic,0)+1

    def status(self):
        missing = sorted(self.expected.keys()-self.received)
        # Jazzy does not include the publisher GID in Python message callbacks.
        # Check the whole reserved domain for extra or missing TF publishers.
        publishers = sorted(p.node_name for p in self.node.get_publishers_info_by_topic('/tf_static'))
        # The reviewed chassis driver also owns base_link -> imu_link after
        # handoff. Conflicting transforms still fail the callback above.
        normal=['camera',self.node.get_name()]
        if publishers!=normal and not (self.live and publishers==sorted(normal+['limo_base'])):
            missing.append('exclusive camera and mount TF publishers')
        return dict(missing=missing,publishers=publishers,successes=self.good,latest_ns=self.samples,
                    mount_sha256=self.digest,absolute_mount_verified=self.live,motion_authorized=False)
