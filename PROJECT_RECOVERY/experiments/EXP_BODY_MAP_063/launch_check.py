from pathlib import Path
import runpy, os, yaml
import live_runtime, route_runtime, search_map, search_course, final_mission, room_map, passive_stack
from launch.actions import GroupAction, ExecuteProcess
from launch_ros.actions import Node
setup=runpy.run_path(str(Path('final_navigation.launch.py').resolve()))['generate_launch_description']
orig=yaml.safe_load(Path('/course/nav2.yaml').read_text())
for label in ['LM-003520','']:
    if label:
        os.environ['LIMO_ROBOT_LABEL']=label
    else:
        os.environ.pop('LIMO_ROBOT_LABEL')
    old=set(Path('/tmp').glob('*.yaml'))
    graph=setup()
    config,=set(Path('/tmp').glob('*.yaml'))-old
    nav=yaml.safe_load(config.read_text())
    assert len(graph.entities)==4
    if not label:
        assert nav['global_costmap']==orig['global_costmap'] and nav['local_costmap']==orig['local_costmap']
        assert not isinstance(graph.entities[2],GroupAction)
        continue
    assert isinstance(graph.entities[2],GroupAction)
    assert graph.entities[2].get_sub_entities()
    services=graph.entities[3].get_sub_entities()
    print('Navigation group',[type(s).__name__ for s in services])
    assert len([n for n in services if isinstance(n,Node)])==8
    for name in ('global_costmap','local_costmap'):
        o=nav[name][name]['ros__parameters']['obstacle_layer']
        assert o['scan']['topic']=='/scan' and o['scan']['marking']
        assert not o['scan']['inf_is_valid'] and 'scan_clearing' not in o
        assert o['observation_sources'].split()==['scan','depth','depth_floor']
        assert o['depth']==orig[name][name]['ros__parameters']['obstacle_layer']['depth']
    assert nav['global_costmap']['global_costmap']['ros__parameters']['track_unknown_space']
    assert nav['planner_server']['ros__parameters']['GridBased']['allow_unknown'] is False
    assert nav['behavior_server']['ros__parameters']['behavior_plugins']==['spin','wait']
print('Checked both launch configurations in isolation. No graph executed.')
