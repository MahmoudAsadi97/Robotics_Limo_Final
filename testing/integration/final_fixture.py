"""Private ROS transport fixture. Synthetic sensors and instant action responses; no motor I/O."""
import json
import math
from search_world import World
from pathlib import Path
import sys
import threading
import tempfile
import mission_stop
import time

from geometry_msgs.msg import TransformStamped, Twist
from nav_msgs.msg import OccupancyGrid, Odometry
from lifecycle_msgs.srv import GetState
from nav2_msgs.action import Spin, NavigateToPose
from rclpy.action import ActionServer, CancelResponse
from rclpy.callback_groups import ReentrantCallbackGroup
from rclpy.task import Future
from rclpy.executors import SingleThreadedExecutor
from sensor_msgs.msg import LaserScan
from std_msgs.msg import Bool, String, UInt16
import speed_gate
from tf2_ros import TransformBroadcaster, StaticTransformBroadcaster

from final_mission import Mission, ROUTE, rclpy
from final_course import wrap


def main():
    if not Path('/.dockerenv').exists() or set(p.name for p in Path('/sys/class/net').iterdir()) != {'lo'}:
        raise RuntimeError('Fixture requires an isolated container with only loopback')
    rclpy.init()
    search = len(sys.argv) > 1 and sys.argv[1] == 'rehearse-search'
    mission = Mission(sys.argv[2] if search else None)
    executor = SingleThreadedExecutor()
    nodes = {}
    def node(name):
        if name not in nodes:
            nodes[name] = rclpy.create_node(name)
            executor.add_node(nodes[name])
        return nodes[name]

    for topic,(pubs,subs) in ROUTE.items():
        for name in pubs: node(name).create_publisher(Twist,topic,1)
        for name in subs: node(name).create_subscription(Twist,topic,lambda _:None,1)
    gate = nodes['course_speed_gate']
    ack = gate.create_publisher(UInt16,speed_gate.APPLIED,1)
    gate.create_subscription(UInt16,speed_gate.TOPIC,lambda msg:ack.publish(msg) if msg.data else None,1)
    guard = nodes['cmd_vel_guard']
    for k,v in [('max_linear',.1),('max_angular',.3),('timeout',.5)]:
        guard.declare_parameter(k,v)
    def active_state(request, response):
        response.current_state.id=3
        return response
    nodes['collision_monitor'].create_service(GetState,'/collision_monitor/get_state',active_state)
    world = node('fixture_scene')
    imu_pose = [0.,0.,0.]
    actions = []
    goal_times = []
    fault_mode = False
    stop_seen = threading.Event()
    pending_spin=[]
    pending_nav=[]
    async def spin(goal):
        goal_times.append(time.monotonic())
        if fault_mode in ('inject','button'):
            done=Future()
            pending_spin.append((goal,done))
            await done
            goal.canceled()
            return Spin.Result()
        angle = goal.request.target_yaw
        imu_pose[2] = wrap(imu_pose[2]+angle)
        actions.append(('spin',angle))
        goal.succeed()
        return Spin.Result()
    async def nav(goal):
        goal_times.append(time.monotonic())
        p = goal.request.pose.pose
        if fault_mode=='map':
            done=Future()
            pending_nav.append((goal,done))
            await done
            goal.canceled()
            return NavigateToPose.Result()
        imu_pose[:] = [p.position.x,p.position.y,2*math.atan2(p.orientation.z,p.orientation.w)]
        actions.append(('navigate',list(imu_pose)))
        goal.succeed()
        return NavigateToPose.Result()
    servers = [ActionServer(nodes['behavior_server'],Spin,'/spin',spin,callback_group=ReentrantCallbackGroup(),
                          cancel_callback=lambda _:CancelResponse.ACCEPT),
               ActionServer(node('bt_navigator'),NavigateToPose,'/navigate_to_pose',nav,
                             callback_group=ReentrantCallbackGroup(),cancel_callback=lambda _:CancelResponse.ACCEPT)]
    stop = world.create_publisher(Bool,'/safety/estop',mission.latched)
    nodes['twist_mux'].create_subscription(Bool,'/safety/remote_estop',
                                           lambda m:stop_seen.set() if m.data else None,mission.latched)
    scanpub = world.create_publisher(LaserScan,'/scan',1)
    odompub = world.create_publisher(Odometry,'/odom',1)
    boxes = world.create_publisher(String,mission.observation_topic,1)
    occupancy = node('slam_toolbox').create_publisher(OccupancyGrid,'/map',mission.latched)
    live = node('live_map').create_publisher(OccupancyGrid,'/map_live',mission.latched)
    grid=OccupancyGrid()
    grid.header.frame_id='map'
    grid.info.width=grid.info.height=120
    grid.info.resolution=.05
    grid.info.origin.position.x=grid.info.origin.position.y=-3.
    grid.info.origin.orientation.w=1.
    layout = sys.argv[3] if len(sys.argv)>3 else 'corner'
    scene = World(layout, 'hidden') if search else None
    samples = []
    def survey():
        if scene:
            scene.scan(tuple(imu_pose))
            grid.data = scene.map.data.tolist()
            samples.append(len(grid.data)-grid.data.count(-1))
        else:
            grid.data = [0]*14400
        grid.header.stamp = world.get_clock().now().to_msg()
        occupancy.publish(grid)
        if pending_nav:
            # Only the fused map changes. LiDAR and the raw map still report a clear route.
            p = pending_nav[0][0].request.pose.pose.position
            col,row = scene.known.index((p.x,p.y))
            grid.data[row*grid.info.width+col] = 100
        live.publish(grid)
    survey()
    world.create_timer(.20, survey)
    dynamic=TransformBroadcaster(world)
    fixed=StaticTransformBroadcaster(world)
    camera=TransformStamped()
    camera.header.frame_id='base_link'; camera.child_frame_id='fixture_rgb_optical'
    q=camera.transform.rotation
    q.x,q.y,q.z,q.w=-.5,.5,-.5,.5
    fixed.sendTransform(camera)
    def tick():
        if mission.supervised:
            (mission.supervisor_dir/'heartbeat').touch()
            if pending_spin and fault_mode=='button':
                mission_stop.request()
        now=world.get_clock().now()
        ts=now.to_msg()
        x,y,yaw=imu_pose
        tf=TransformStamped()
        tf.header.frame_id='map'; tf.header.stamp=ts; tf.child_frame_id='base_link'
        tf.transform.translation.x,tf.transform.translation.y=x,y
        tf.transform.rotation.z,tf.transform.rotation.w=math.sin(yaw/2),math.cos(yaw/2)
        dynamic.sendTransform(tf)
        odom=Odometry()
        odom.header.stamp=ts; odom.header.frame_id='odom'; odom.child_frame_id='base_link'
        odom.pose.pose.position.x,odom.pose.pose.position.y=x,y
        odompub.publish(odom)
        ls=LaserScan()
        ls.header.stamp=ts; ls.header.frame_id='laser_link'
        ls.angle_min=-math.pi; ls.angle_max=math.pi; ls.angle_increment=math.pi/180
        ls.range_min=.03; ls.range_max=8.; ls.ranges=[.1 if fault_mode is True or (pending_spin and fault_mode=='inject') else 2.]*361
        scanpub.publish(ls)
        if pending_spin and pending_spin[0][0].is_cancel_requested:
            _,done=pending_spin.pop()
            done.set_result(True)
        if pending_nav and pending_nav[0][0].is_cancel_requested:
            _,done=pending_nav.pop()
            done.set_result(True)
        points=[]
        objects = [scene.point] if search else [(2.,0.),(0.,-1.7)]
        for bx,by in objects:
            if search and not scene.visible((x,y,yaw)):
                continue
            dx,dy=bx-x,by-y
            forward=dx*math.cos(yaw)+dy*math.sin(yaw)
            right=dx*math.sin(yaw)-dy*math.cos(yaw)
            if abs(math.atan2(right,forward)) < math.radians(31):
                points.append([right,0.,forward])
        boxes.publish(String(data=json.dumps(dict(stamp_ns=now.nanoseconds,rgb_stamp_ns=now.nanoseconds,
                                                  frame=camera.child_frame_id,points=points,
                                                  target=mission.requested,scores=[.72]*len(points)))))
        stop.publish(Bool(data=False))
    world.create_timer(.04,tick)
    thread=threading.Thread(target=executor.spin,daemon=True)
    thread.start()
    try:
        # Discovery and timer callbacks can arrive in either order; use the live preflight.
        end=time.monotonic()+10
        while time.monotonic()<end:
            mission.tick()
            reasons=mission.issues()
            if not reasons: break
        if reasons: raise RuntimeError(reasons)
        started = time.monotonic()
        result = mission.execute_approved()
        assert result == 0 and not mission.armed
        spins=[a for k,a in actions if k=='spin']
        navs=[a for k,a in actions if k=='navigate']
        if search:
            assert samples[-1] > samples[0]
            print(json.dumps(dict(initial_known_cells=samples[0], final_known_cells=samples[-1])), flush=True)
            assert goal_times[0] - started >= 10.
            print(json.dumps(dict(first_goal_after_s=goal_times[0]-started)), flush=True)
            assert len(navs) >= 4
            arrival = next(i for i,pose in enumerate(navs)
                           if abs(math.dist(pose[:2], scene.point)-.65) < .02)
            assert arrival > 0 and len(navs) == (arrival+1)*2
            assert all(math.dist(a[:2], b[:2]) < .02 for a,b in
                       zip(reversed(navs[:arrival]), navs[arrival+1:-1]))
            print(json.dumps(dict(layout=layout, target=mission.requested)), flush=True)
        else:
            assert all(abs(a-b)<1e-5 for a,b in zip(spins,[-math.pi/4]*4+[math.pi/4]*4))
            assert len(spins)==9 and len(navs)==2 and math.hypot(navs[0][0],navs[0][1]+1.05)<.02
        assert math.hypot(*navs[-1][:2])<.001
        print(json.dumps(dict(fixture='private ROS actions, ideal pose updates',rotations_rad=spins,
                              navigation_goals=navs,physical_wheel_commands=0)),flush=True)
        # Exercise one independent mid-action fault in each isolated run.
        blocked = search and layout == 'junction'
        fault_mode = 'map' if blocked else 'inject'
        expected = 'live map closed the active corridor' if blocked else 'lidar_stop'
        button = search and layout == 'partition'
        if button:
            mission.supervisor_dir = Path(tempfile.mkdtemp(prefix=mission_stop.PREFIX))
            (mission.supervisor_dir/'heartbeat').touch()
            (mission.supervisor_dir/mission_stop.CAP).write_text("80")
            mission.supervised = True
            fault_mode = 'button'
            expected = 'dashboard stop requested'
        pending = pending_nav if blocked else pending_spin
        try:
            mission.execute_approved()
        except RuntimeError as err:
            assert expected in str(err),err
        else: raise AssertionError('active action continued through a stop')
        assert stop_seen.wait(1)
        end=time.monotonic()+1
        while pending and time.monotonic()<end: mission.tick()
        assert not pending
        if button:
            assert mission_stop.status() == 'requested'
            print(json.dumps(dict(fault=expected,active_spin_cancelled=True,
                                  remote_stop_received=True)),flush=True)
        elif blocked:
            print(json.dumps(dict(fault=expected,active_navigation_cancelled=True,
                                  remote_stop_received=True)),flush=True)
        else:
            print(json.dumps(dict(fault='near obstacle during accepted spin',active_spin_cancelled=True,
                                  remote_stop_received=True)),flush=True)
        fault_mode=True
        end=time.monotonic()+1
        while time.monotonic()<end:
            mission.tick()
            if 'lidar_stop' in mission.issues(): break
        assert 'lidar_stop' in mission.issues()
        count=len(goal_times)
        try:
            mission.execute_approved()
        except RuntimeError as err:
            assert 'lidar_stop' in str(err),err
        else: raise AssertionError('unsafe scan admitted')
        assert len(goal_times)==count and stop_seen.wait(1)
        print(json.dumps(dict(fault='lidar_stop',additional_motion_goals=0,remote_stop_received=True)),flush=True)
    finally:
        executor.shutdown()
        thread.join(timeout=2)
        for server in servers: server.destroy()
        for n in nodes.values(): n.destroy_node()
        mission.node.destroy_node()
        rclpy.shutdown()


if __name__=='__main__':
    main()
