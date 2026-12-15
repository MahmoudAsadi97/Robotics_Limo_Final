"""Navigation services for the commissioned classroom base; the supervisor owns hardware bring-up."""
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import ExecuteProcess, GroupAction, IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch_ros.actions import Node, SetRemap
from pathlib import Path
import os
import yaml


def include(package, filename, **arguments):
    path = Path(get_package_share_directory(package))/'launch'/filename
    return IncludeLaunchDescription(PythonLaunchDescriptionSource(str(path)),launch_arguments=arguments.items())


def configure_forward_navigation(settings):
    """Keep the LM-003520 controller, smoother and mission tree consistent."""
    controller = settings['controller_server']['ros__parameters']
    follow = controller['FollowPath']
    smoother = settings['velocity_smoother']['ros__parameters']
    if (controller['controller_plugins'] != ['FollowPath']
            or follow['plugin'] != 'nav2_regulated_pure_pursuit_controller::RegulatedPurePursuitController'
            or follow['allow_reversing'] is not False
            or follow['use_collision_detection'] is not True
            or follow['max_allowed_time_to_collision_up_to_carrot'] != 1.0):
        raise ValueError('Expected LM-003520 forward-only pursuit with collision detection')
    if (smoother['min_velocity'] != [0.0, 0.0, -0.3]
            or smoother['max_velocity'] != [0.1, 0.0, 0.3]):
        raise ValueError('Unexpected LM-003520 velocity smoother limits')
    tree = Path(__file__).resolve().with_name('forward_navigation.xml')
    if not tree.is_file():
        raise FileNotFoundError(tree)
    settings['bt_navigator']['ros__parameters']['default_nav_to_pose_bt_xml'] = str(tree)


def footprint_navigation(config):
    """Same course Nav2 graph with a single room map producer for LM-003520."""
    common = [config, {'use_sim_time': False}]
    velocity = [('cmd_vel', 'cmd_vel_nav')]
    services = [
        ('nav2_controller', 'controller_server', velocity),
        ('nav2_planner', 'planner_server', []),
        ('nav2_behaviors', 'behavior_server', velocity),
        ('nav2_velocity_smoother', 'velocity_smoother',
         velocity+[('cmd_vel_smoothed','/course/smoothed')]),
        ('nav2_bt_navigator', 'bt_navigator', []),
    ]
    nodes = []
    for package, name, remaps in services:
        # A global __node remap on controller_server renames its costmap too.
        nodes.append(Node(package=package, executable=name, parameters=common,
                          remappings=remaps, **({} if name=='controller_server' else {'name': name})))
    nodes.append(ExecuteProcess(cmd=['/usr/bin/python3','-Bu',str(Path(__file__).with_name('room_map.py')),
                                     '--ros-args','--params-file',config], output='screen'))
    for name in ('bump_guard','depth_obstacles'):
        nodes.append(Node(package='limo_nav2', executable=name+'.py', name=name, parameters=common))
    nodes.append(Node(package='limo_mapping', executable='activate', name='activate_navigation',
                      output='screen', parameters=[{'use_sim_time':False, 'call_timeout':10.,
                                                   'node_names':[name for _,name,_ in services]}]))
    return nodes


def generate_launch_description():
    if not Path('/course/nav2.yaml').is_file():
        raise FileNotFoundError('Mount the prepared private course overlay at /course')
    settings = yaml.safe_load(Path('/course/nav2.yaml').read_text())
    costmap = settings['global_costmap']['global_costmap']['ros__parameters']
    mapper = Path(get_package_share_directory('limo_mapping'))/'config/mapping.yaml'
    slam = yaml.safe_load(mapper.read_text())['slam_toolbox']['ros__parameters']
    if (slam['mode'] != 'mapping' or slam.get('map_file_name')
            or costmap['static_layer']['map_topic'] != '/map_live'
            or costmap['track_unknown_space'] is not True
            or settings['planner_server']['ros__parameters']['GridBased']['allow_unknown'] is not False):
        raise ValueError('Prepare a new online mapping overlay with unknown travel disabled')
    # A fallback endpoint 0.30 m away can pass NavFn and miss the mission's
    # 0.12 m home limit. Require the actual goal cell. The controller still
    # applies its own 0.08 m arrival tolerance.
    settings['planner_server']['ros__parameters']['GridBased']['tolerance'] = 0.0
    filtered = os.environ.get('LIMO_ROBOT_LABEL')=='LM-003520'
    if filtered:
        configure_forward_navigation(settings)
        # Only the SLAM input is remapped. Both obstacle layers and the
        # collision monitor retain the unmodified LiDAR measurements.
        shape=yaml.safe_load(costmap['footprint'])
        if (shape!=[[.161,.11],[.161,-.11],[-.161,-.11],[-.161,.11]]
                or costmap['robot_base_frame']!='base_link' or costmap['footprint_padding']!=.01):
            raise ValueError('Unexpected LM-003520 global footprint')
        for layer in ('static_layer','obstacle_layer'):
            costmap[layer]['footprint_clearing_enabled']=True
        if slam['scan_topic']!='/scan' or slam['base_frame']!='base_footprint':
            raise ValueError('Unexpected SLAM input or reference frame')
        for name in ('global_costmap','local_costmap'):
            grid=settings[name][name]['ros__parameters']
            obstacles=grid['obstacle_layer']
            if (yaml.safe_load(grid['footprint'])!=shape or grid['robot_base_frame']!='base_link'
                    or grid['footprint_padding']!=.01 or obstacles['scan']['topic']!='/scan'
                    or obstacles['observation_sources'].split()!=['scan','scan_clearing','depth','depth_floor']):
                raise ValueError('Unexpected obstacle inputs or geometry for '+name)
            # Missing/occluded beams are not free-space measurements.
            obstacles.pop('scan_clearing')
            obstacles['observation_sources']='scan depth depth_floor'
            obstacles['scan']['inf_is_valid']=False
    # Keep both publishers in the supervised route. The LM-003520 mission
    # can explicitly request Spin, but its navigation tree never does.
    settings['behavior_server']['ros__parameters']['behavior_plugins'] = ['spin', 'wait']
    # At 0.30 rad/s even an unobstructed half turn takes over ten seconds.
    settings['controller_server']['ros__parameters']['progress_checker']['movement_time_allowance'] = 18.0
    if os.environ.get('LIMO_REGISTERED_DEPTH')=='color':
        # Leave time for acquisition, projection and DDS before the 250 ms veto.
        settings['depth_obstacles']['ros__parameters']['rate'] = 10.0
    import tempfile
    with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False) as config:
        yaml.safe_dump(settings, config)
    mapping = include('limo_mapping','mapping.launch.py')
    if filtered:
        mapping = GroupAction([SetRemap(src='/scan',dst='/mapping/body_scan'),mapping])
        navigation = footprint_navigation(config.name)
    else:
        navigation = [include('limo_nav2','nav2.launch.py',params_file=config.name,cmd_vel='/course/smoothed')]
    return LaunchDescription([
        ExecuteProcess(cmd=['/usr/bin/python3','-B',str(Path(__file__).with_name('speed_gate.py'))],
                       output='screen'),
        include('limo_safety','safety.launch.py'),
        mapping,
        # Only the Nav2 group sees this remap. Automatic bump recovery cannot send
        # reverse commands into the physical mux. The independent obstacle monitor stays active.
        GroupAction([
            SetRemap(src='/nav/recovery_cmd_vel',dst='/course/unrouted_recovery'),
            # The live Dabai stream is registered to color. Use its intrinsics
            # also for the low-obstacle detector's preferred depth-info topic.
            *([SetRemap(src='/camera/depth/camera_info',dst='/camera/color/camera_info')]
              if os.environ.get('LIMO_REGISTERED_DEPTH')=='color' else []),
            *navigation,
        ]),
    ])
