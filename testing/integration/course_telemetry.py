"""Fixed Jazzy-to-Foxy dashboard channels. Only a source sample creates a viewer publisher."""
import array
import json

from nav_msgs.msg import OccupancyGrid, Odometry, Path
from rclpy.qos import QoSProfile, QoSDurabilityPolicy, QoSReliabilityPolicy
from rosidl_runtime_py import set_message_fields
from rosidl_runtime_py.convert import message_to_ordereddict
from std_msgs.msg import String

TOPICS = {'/map': OccupancyGrid, '/odom': Odometry, '/plan': Path, '/mission/state': String}
PREFIX = '/course_dashboard'
MAX_GRID = 4 * 1024 * 1024
MAX_JSON = 1024 * 1024
MAX_POSES = 2048


def encode(topic, msg):
    meta = {'topic': topic}
    if topic == '/map':
        if not 0 < len(msg.data) == msg.info.width * msg.info.height <= MAX_GRID:
            raise ValueError('unsupported grid dimensions')
        meta['header'] = message_to_ordereddict(msg.header)
        meta['info'] = message_to_ordereddict(msg.info)
        return meta, memoryview(msg.data).cast('B')
    if topic == '/plan' and len(msg.poses) > MAX_POSES:
        raise ValueError('plan exceeds dashboard pose limit')
    if topic == '/mission/state' and len(msg.data) > 65536:
        raise ValueError('mission state exceeds dashboard limit')
    body = json.dumps(message_to_ordereddict(msg), allow_nan=False, separators=(',', ':')).encode()
    if len(body) > MAX_JSON:
        raise ValueError('telemetry exceeds dashboard byte limit')
    return meta, body


def decode(meta, body):
    topic = meta['topic']
    msg = TOPICS[topic]()
    if topic == '/map':
        grid = meta['info']
        if not 0 < len(body) == grid['width'] * grid['height'] <= MAX_GRID:
            raise ValueError('incorrect dashboard grid dimensions')
        set_message_fields(msg.header, meta['header'])
        set_message_fields(msg.info, grid)
        cells = array.array('b')
        cells.frombytes(body)
        msg.data = cells
    else:
        if len(body) > MAX_JSON:
            raise ValueError('dashboard JSON exceeds limit')
        fields = json.loads(body)
        if topic == '/plan' and len(fields['poses']) > MAX_POSES:
            raise ValueError('plan exceeds dashboard pose limit')
        set_message_fields(msg, fields)
    return msg


def subscribe(node, transmit, map_source='/map'):
    """Match the map source's durability and announce withdrawals for previous samples."""
    # Preserve the dashboard wire format while selecting the ROS grid used for planning.
    if map_source not in ('/map', '/map_live'):
        raise ValueError('unsupported grid source')

    def source(topic):
        return map_source if topic == '/map' else topic

    sent = set()
    subscriptions = {}
    map_qos = None

    def sample(topic, message):
        try:
            meta, body = encode(topic, message)
        except (ValueError, TypeError) as error:
            node.get_logger().warn(f'Dashboard skipped {topic}: {error}')
            return
        transmit(meta, body)
        sent.add(topic)

    def attach(topic, durable):
        qos = QoSProfile(depth=1, reliability=QoSReliabilityPolicy.BEST_EFFORT)
        if durable:
            qos.durability = QoSDurabilityPolicy.TRANSIENT_LOCAL
        subscriptions[topic] = node.create_subscription(
            TOPICS[topic], source(topic), lambda msg: sample(topic, msg), qos)

    def discover():
        nonlocal map_qos
        infos = node.get_publishers_info_by_topic(map_source)
        durable = bool(infos) and all(e.qos_profile.durability == QoSDurabilityPolicy.TRANSIENT_LOCAL for e in infos)
        if map_qos != durable:
            if '/map' in subscriptions:
                node.destroy_subscription(subscriptions.pop('/map'))
            attach('/map', durable)
            map_qos = durable
        for topic in list(sent):
            if node.count_publishers(source(topic)) == 0:
                transmit(dict(topic=topic, withdrawn=True), b'')
                sent.discard(topic)

    for topic in TOPICS:
        if topic != '/map':
            attach(topic, False)
    discover()
    node.create_timer(.5, discover)


class DashboardPublishers:
    def __init__(self, node):
        self.node = node
        self.publishers = {}
        self.qos = QoSProfile(depth=1, durability=QoSDurabilityPolicy.TRANSIENT_LOCAL)

    def receive(self, meta, body):
        topic = meta['topic']
        if meta.get('withdrawn'):
            if body:
                raise ValueError('a source withdrawal cannot include data')
            if topic in self.publishers:
                self.node.destroy_publisher(self.publishers.pop(topic))
            return
        msg = decode(meta, body)
        if topic not in self.publishers:
            self.publishers[topic] = self.node.create_publisher(TOPICS[topic], PREFIX + topic, self.qos)
        self.publishers[topic].publish(msg)
