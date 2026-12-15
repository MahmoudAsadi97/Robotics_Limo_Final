"""Find, stand off and return in a private, simulated ROS world."""
import copy
import cv2
import numpy as np
from box_tag import DICT, TAG_ID, identify
import json
import math
from pathlib import Path
import re
import sys
import time

from rclpy.time import Time
from tf2_ros import Buffer, TransformListener
from nav2_msgs.srv import GetCostmap
from ros_rehearsal import Rehearsal, ros_stack, require, transform, room_scan, cell
from tracking import track


def wrap(angle):
    return math.atan2(math.sin(angle), math.cos(angle))


def command(text):
    text = ' '.join(text.lower().rstrip('.!').split())
    return re.fullmatch(r'(?:find|go to|reach|approach) (?:my |the |a )?(?:black ?box|backbox)'
                        r'(?: and (?:return|come back|go back)(?: home| to (?:the start|the starting point|where (?:you|it) started))?)?',text) is not None


def ray_hit(x, y, dx, dy, rect):
    """First nonnegative ray intersection with an axis-aligned rectangle."""
    near, far = 0., math.inf
    for pos, direction, low, high in ((x,dx,rect[0],rect[2]), (y,dy,rect[1],rect[3])):
        if abs(direction) < 1e-10:
            if not low <= pos <= high:
                return math.inf
        else:
            a,b = sorted(((low-pos)/direction, (high-pos)/direction))
            near, far = max(near,a), min(far,b)
    return near if near <= far else math.inf


def project(pose, xy):
    x,y,a = pose
    dx,dy = xy
    return x+math.cos(a)*dx-math.sin(a)*dy, y+math.sin(a)*dx+math.cos(a)*dy


def inverse(pose, xy):
    x,y,a = pose
    return project((0.,0.,-a), (xy[0]-x,xy[1]-y))


def planning_grid(grid):
    """Pad unknown and occupied cells for the classroom footprint and tracking margin."""
    planning=copy.deepcopy(grid)
    cells=np.asarray(grid.data,dtype=np.int8).reshape(grid.info.height,grid.info.width)
    radius=math.ceil(.24/grid.info.resolution)
    yy,xx=np.ogrid[-radius:radius+1,-radius:radius+1]
    kernel=(xx*xx+yy*yy <= radius*radius).astype(np.uint8)
    mask=cv2.dilate((cells!=0).astype(np.uint8),kernel,borderType=cv2.BORDER_CONSTANT,borderValue=1)
    padded=cells.copy()
    padded[(cells==0)&(mask!=0)]=100
    planning.data=padded.ravel().tolist()
    return planning


class BoxWorld(Rehearsal):
    def __init__(self, mode):
        super().__init__()
        self.pose = (0.,0.,0.)  # Initial odometry reference, before search.
        self.home = tuple(self.pose)
        self.barriers = [(-.84,-.22,-.65,.22)]
        self.box = (-1.75,-.10,-1.50,.10) if mode != 'absent' else None
        self.mode = mode
        self.legs, self.views = [], []
        self.buffer = Buffer()
        self.listener = TransformListener(self.buffer, self.node)
        self.distance_min = math.inf

    def tick(self):
        stamp = self.stamp()
        x,y,a = self.pose
        tf = transform(stamp,'odom_fused','base_footprint',x)
        tf.transform.translation.y = y
        tf.transform.rotation.z,tf.transform.rotation.w = math.sin(a/2),math.cos(a/2)
        self.tf.sendTransform(tf)
        scan = room_scan(stamp,0.)
        scan.angle_increment = math.pi / 720
        scan.ranges = [0.] * 1441
        rects = self.barriers + ([self.box] if self.box else [])
        for i in range(len(scan.ranges)):
            yaw = a + scan.angle_min + i*scan.angle_increment
            dx,dy=math.cos(yaw),math.sin(yaw)
            wall_x = ((2.5 if dx>0 else -2.5)-x)/dx if abs(dx)>1e-9 else math.inf
            wall_y = ((2. if dy>0 else -2.)-y)/dy if abs(dy)>1e-9 else math.inf
            scan.ranges[i] = min(wall_x,wall_y,*(ray_hit(x,y,dx,dy,r) for r in rects))
        self.distance_min = min(self.distance_min,min(scan.ranges))
        require(min(scan.ranges) > .205, 'simulated obstacle intersects body clearance')
        self.scan_pub.publish(scan)
        import rclpy
        rclpy.spin_once(self.node,timeout_sec=.02)
        time.sleep(.025)

    def settle(self, seconds):
        end=time.monotonic()+seconds
        self.wait(lambda:time.monotonic()>=end,'scan and transform delivery')

    def transform_map_odom(self):
        tf=self.buffer.lookup_transform('map','odom_fused',Time()).transform
        return tf.translation.x,tf.translation.y,2*math.atan2(tf.rotation.z,tf.rotation.w)

    def turn(self, heading):
        change=wrap(heading-self.pose[2])
        steps=max(1,math.ceil(abs(change)/.13))
        for _ in range(steps):
            self.pose=(*self.pose[:2],wrap(self.pose[2]+change/steps))
            self.tick()

    def camera(self):
        # Synthetic RGB-D oracle in this world only. Reports bearing/range if line of sight is clear.
        if self.box is None:
            return None
        x,y,a=self.pose
        cx,cy=(self.box[0]+self.box[2])/2,(self.box[1]+self.box[3])/2
        distance=math.hypot(cx-x,cy-y)
        dx,dy=(cx-x)/distance,(cy-y)/distance
        bearing=wrap(math.atan2(dy,dx)-a)
        if abs(bearing)>math.radians(31):
            return None
        depth=ray_hit(x,y,dx,dy,self.box)
        if any(ray_hit(x,y,dx,dy,r)<depth for r in self.barriers):
            return None
        # Render the marked face using the synthetic camera, then decode its pixels.
        # The target plane faces the camera in this idealized identification fixture.
        focal=520.
        optical_z=depth*math.cos(bearing)
        size=round(.08*focal/optical_z)
        u=round(320-focal*math.tan(bearing))
        left,top=u-size//2,240-size//2
        if size<12 or left<0 or left+size>=640 or top<0 or top+size>=480:
            return None
        image=np.full((480,640),210,np.uint8)
        image[top:top+size,left:left+size]=cv2.aruco.drawMarker(DICT,TAG_ID,size)
        observed=identify(cv2.cvtColor(image,cv2.COLOR_GRAY2RGB),focal)
        if observed['status']!='identified':
            return None
        return observed['bearing_rad'],observed['range_m']

    def sweep(self):
        initial=self.pose[2]
        for j in range(8):
            self.turn(wrap(initial+j*math.pi/4))
            self.settle(.2)
            sight=self.camera()
            self.views.append(dict(xy=self.pose[:2],yaw=self.pose[2],visible=sight is not None))
            if sight is not None:
                return sight
        return None

    def leg(self, name, goal):
        # Goals and home are kept in the same simulated odometry frame; transform afresh for each plan.
        self.settle(.7)
        tf=self.transform_map_odom()
        start=project(tf,self.pose[:2])
        end=project(tf,goal)
        grid=self.maps[-1]
        for x,y in (start,end):
            require(grid.data[cell(grid,x,y)] == 0, f'unknown/occupied endpoint for {name}: {(x,y)}, value={grid.data[cell(grid,x,y)]}, tf={tf}, start={start}, goal={end}')
        # Protect the full circular footprint plus a tracking margin at the planning boundary.
        # Keep unseen cells hazardous; the independent tracker still checks the original grid.
        planning=planning_grid(grid)
        if any(planning.data[cell(planning,*point)]!=0 for point in (start,end)):
            print(f'{name} lacks clearance. start={start}, goal={end}',file=sys.stderr)
            return False
        self.feed_map.publish(planning)
        def ready():
            current=self.call(self.costs.call_async(GetCostmap.Request()), 'costmap').map
            m=current.metadata
            if (m.size_x,m.size_y)!=(grid.info.width,grid.info.height) or m.resolution <= 0:
                return False
            if abs(m.origin.position.x-grid.info.origin.position.x)>.001 or abs(m.origin.position.y-grid.info.origin.position.y)>.001:
                return False
            # Verify every requested occupied and unknown cell at the planner boundary.
            return all((v!=100 or c==254) and (v!=-1 or c in (253,254,255)) for v,c in zip(planning.data,current.data))
        self.wait(ready,'matching planner grid')
        response=self.path(start,end)
        if response.status!=4 or response.result.error_code or len(response.result.path.poses)<2:
            return False
        pts=[p.pose.position for p in response.result.path.poses]
        def observe(x,y,yaw,step):
            self.pose=(*inverse(tf,(x,y)),wrap(yaw-tf[2]))
            if step%5==0:
                self.tick()
        print(f'{name}: {start} -> {end}; free={grid.data.count(0)}, unknown={grid.data.count(-1)}',file=sys.stderr)
        stats=track(grid,pts,start,end,initial_yaw=wrap(self.pose[2]+tf[2]),observe=observe)
        self.tick()
        self.legs.append(dict(name=name,planned_poses=len(pts),tracking=stats,odom_endpoint=self.pose))
        return True

    def mission(self):
        self.activate('slam_toolbox')
        self.wait(lambda:self.maps and self.maps[-1].data.count(100)>20,'mapped room')
        self.feed_map.publish(self.maps[-1])
        self.activate('planner_server')
        self.wait(self.planner.server_is_ready,'planner')
        self.costs=self.node.create_client(GetCostmap,'/global_costmap/get_costmap')
        self.wait(self.costs.service_is_ready,'global costmap')
        sight=self.sweep()
        if sight is None:
            if not self.leg('search_viewpoint',(-.4,1.25)):
                return 'search_blocked'
            sight=self.sweep()
        if sight is None:
            if not self.leg('return_after_search',self.home[:2]):
                return 'search_exhausted_return_blocked'
            self.turn(self.home[2])
            require(math.dist(self.pose[:2],self.home[:2])<=.07,'home tolerance missed after search')
            return 'search_exhausted_returned_home'
        bearing,r=sight
        heading=self.pose[2]+bearing
        origin=self.pose[:2]
        if r < .45:
            return 'approach_blocked'
        for stand_off in (.55,.60,.65,.70,.75):
            goal=(origin[0]+(r-stand_off)*math.cos(heading), origin[1]+(r-stand_off)*math.sin(heading))
            if self.leg('approach',goal):
                break
        else:
            return 'approach_blocked'
        self.turn(heading)
        sight=self.camera()
        if sight is None or not .42 <= sight[1] <= .85:
            return 'arrival_unconfirmed'
        self.arrival=dict(standoff_m=sight[1],bearing_rad=sight[0],position=self.pose[:2])
        if not self.leg('return_home',self.home[:2]):
            return 'return_blocked'
        self.turn(self.home[2])
        require(math.dist(self.pose[:2],self.home[:2])<=.07 and abs(wrap(self.pose[2]-self.home[2]))<=.02,
                'home tolerance missed')
        return 'returned_home'


def main():
    request=json.loads(Path('/target.json').read_text())
    mode=request['fixture']
    if not command(request['instruction']) or mode not in ('visible_after_search','absent'):
        raise ValueError('unsupported black-box rehearsal request')
    with ros_stack():
        world=BoxWorld(mode)
        outcome=world.mission()
        print(json.dumps(dict(mode='synthetic range, vision, odometry and motion', instruction=request['instruction'],
                              outcome=outcome,home=world.home,final_pose=world.pose,views=world.views,
                              legs=world.legs,arrival=getattr(world,'arrival',None),map_updates=len(world.maps),
                              closest_simulated_return_m=world.distance_min, wheel_commands=0),indent=2))


if __name__=='__main__':
    main()
