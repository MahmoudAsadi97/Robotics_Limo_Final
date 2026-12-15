"""Deterministic geometry sweep. No ROS, model or device access."""
import csv
import math
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'testing/integration'))
from search_course import run_search, verify_pose
from search_demo import Simulator, known_area
from search_world import LAYOUTS, PLACEMENTS


def trial(layout, placement, heading):
    sim = Simulator('red backpack', layout=layout, placement=placement)
    sim.current = home = (0.,0.,math.radians(heading))
    initial = known_area(sim)
    try:
        result = run_search(sim, 'find a red backpack')
        verify_pose(sim.pose(),home)
    except (ValueError,RuntimeError) as error:
        result = 'stopped: '+str(error)
    views = sum(e['event']=='exploring' for e in sim.events)
    return [layout,placement,heading,result,views,round(sim.travel,3),round(initial,3),round(known_area(sim),3)]


if __name__ == '__main__':
    writer = csv.writer(sys.stdout,lineterminator='\n')
    writer.writerow(['room','placement','initial_yaw_deg','outcome','new_views','travel_m',
                     'initial_free_m2','final_free_m2'])
    for room in LAYOUTS:
        for location in PLACEMENTS:
            for yaw in range(0,360,45):
                writer.writerow(trial(room,location,yaw))
