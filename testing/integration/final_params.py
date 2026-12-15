"""Generate conservative parameters for the pinned final-course stack in its private directory."""
from pathlib import Path
import json
import sys
import yaml

root=Path(__file__).resolve().parents[2]
limits=json.loads((root/'PROJECT_RECOVERY/config/safety.example.json').read_text())
dest=Path(sys.argv[1])
nav=yaml.safe_load((dest/'src/limo_nav2/config/nav2_params.yaml').read_text())
speed,turn=limits['speed_cap_m_s'],limits['turn_cap_rad_s']
# Search can inspect the boundary of known space but must not route through unknown cells.
costmap = nav['global_costmap']['global_costmap']['ros__parameters']
costmap['track_unknown_space'] = True
costmap['static_layer']['map_topic'] = '/map_live'
nav['planner_server']['ros__parameters']['GridBased']['allow_unknown'] = False
controller=nav['controller_server']['ros__parameters']
controller['FollowPath'].update(desired_linear_vel=speed,rotate_to_heading_angular_vel=turn,
                               regulated_linear_scaling_min_speed=speed)
controller['general_goal_checker']['yaw_goal_tolerance']=.12
nav['behavior_server']['ros__parameters']['max_rotational_vel']=turn
nav['velocity_smoother']['ros__parameters'].update(max_velocity=[speed,0.,turn],min_velocity=[0.,0.,-turn])
guard={'cmd_vel_guard':{'ros__parameters':{'max_linear':speed,'max_angular':turn,'timeout':.5,'rate':20.}}}
for name,config in [('nav2',nav),('guard',guard)]:
    (dest/(name+'.yaml')).write_text(yaml.safe_dump(config,sort_keys=False))
