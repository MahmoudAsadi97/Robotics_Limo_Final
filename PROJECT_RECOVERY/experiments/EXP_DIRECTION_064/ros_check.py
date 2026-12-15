"""Jazzy message decoding, isolated launch and recorded timing checks. No graph."""
from array import array
from pathlib import Path
import runpy
from unittest.mock import patch
import xml.etree.ElementTree as ET
import yaml
import numpy as np
from sensor_msgs.msg import CameraInfo, LaserScan, Image
import verify
import directional_clearance as dc
import live_runtime
from launch.actions import GroupAction
from launch_ros.actions import Node

def stamp(m,frame,ts):
    m.header.frame_id=frame
    m.header.stamp.sec,m.header.stamp.nanosec=divmod(ts,10**9)

def check():
    verify.ROOT=Path('/home/student/.local/state/limo-nav')
    params=verify.geometry()
    total=0
    nose_gaps=[]
    for name,*capture in verify.CAPTURES:
        stream=dc.Pairs()
        for data,z,k,dt,st in verify.paired(*capture,params):
            scan=LaserScan(**params)
            scan.ranges=data.ranges
            stamp(scan,dc.LASER,st)
            info=CameraInfo(width=640,height=480)
            info.k=[float(x) for x in (k[0],0,k[2],0,k[1],k[3],0,0,1)]
            stamp(info,dc.COLOR,dt)
            mm=np.rint(z*1000.).astype('<u2')
            mm[~np.isfinite(z)]=0
            depth=Image(width=640,height=480,step=1280,encoding='16UC1',data=array('B',mm.tobytes()))
            stamp(depth,dc.COLOR,dt)
            stream.info(info)
            stream.depth(depth)
            now=max(st,dt)
            with patch.object(dc.time,'time_ns',return_value=now):
                report=stream.scan(scan)
                assert stream.scan(scan)['forward_issue']=='out_of_order_scan'
            assert report==dc.evaluate(scan,z,k,dt,dt,now)
            assert report['side_gaps'] and report['turn_issue']=='lidar_stop'
            assert dc.veto(report,.08,0.,now) and dc.veto(report,0.,.2,now)
            assert dc.evaluate(scan,z,k,dt,dt,now+dc.AGE_NS)['forward_issue']=='stale_or_future_pair'
            assert dc.evaluate(scan,z,k,dt,dt,now-1)['forward_issue']=='stale_or_future_pair'
            assert dc.evaluate(scan,z,k,dt,st-dc.SKEW_NS-1,now)['forward_issue']=='unsynchronized_depth'
            depth.header.frame_id='camera_depth_optical_frame'
            bad=dc.Pairs()
            bad.info(info)
            bad.depth(depth)
            assert bad.scan(scan)['forward_issue']=='unregistered_depth'
            # From the floor-referenced pose, intersect valid depth rays with
            # the horizontal LiDAR plane before the measured depth surface.
            v,u=np.nonzero(np.isfinite(z)&(z>0)&(z<=8.))
            rays=np.stack(((u-k[2])/k[0],(v-k[3])/k[1],np.ones_like(v)))
            x,y,h=dc.ROTATION@rays
            t=(dc.LASER_Z-dc.OPTICAL[2])/h
            ok=(t>0)&(t<=z[v,u])&(np.abs(dc.OPTICAL[1]+t*y)<.11)
            nose_gaps.append(float((dc.OPTICAL[0]+x[ok]*t[ok]).min()-dc.NOSE))
            total+=1
    print('Jazzy message pairs',total,'nearest laser-plane evidence past nose (m)',
          round(min(nose_gaps),4),round(max(nose_gaps),4))
    launch=runpy.run_path('final_navigation.launch.py')
    old=set(Path('/tmp').glob('*.yaml'))
    graph=launch['generate_launch_description']()
    path,=set(Path('/tmp').glob('*.yaml'))-old
    cfg=yaml.safe_load(path.read_text())
    assert isinstance(graph.entities[2],GroupAction)
    assert sum(isinstance(n,Node) for n in graph.entities[3].get_sub_entities())==8
    for name in ('global_costmap','local_costmap'):
        layer=cfg[name][name]['ros__parameters']['obstacle_layer']
        assert layer['scan']['topic']=='/scan' and layer['scan']['marking']
        assert layer['depth']['marking'] and not layer['scan']['inf_is_valid']
    assert cfg['planner_server']['ros__parameters']['GridBased']['allow_unknown'] is False
    bt=cfg['bt_navigator']['ros__parameters']['default_nav_to_pose_bt_xml']
    assert Path(bt)==Path('forward_navigation.xml').resolve()
    tags={n.tag for n in ET.parse(bt).iter()}
    assert {'IsPathValid','ComputePathToPose','FollowPath'}<=tags
    assert not tags & {'Spin','BackUp','ClearEntireCostmap','RecoveryNode'}
    cfg['controller_server']['ros__parameters']['FollowPath']['allow_reversing']=True
    try:
        launch['configure_forward_navigation'](cfg)
    except ValueError:
        pass
    else:
        raise AssertionError('Reverse setting accepted')
    print('Forward navigation settings, raw scan, depth and behavior tree checked. No graph or device.')

if __name__=='__main__':
    check()
