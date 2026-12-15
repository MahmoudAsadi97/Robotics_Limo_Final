"""Measure Nav2's footprint handling without editing the input scans or SLAM map."""
import json
import math
import os
import time

import numpy as np
from geometry_msgs.msg import PolygonStamped
from rcl_interfaces.srv import GetParameters, SetParametersAtomically
from rclpy.parameter import Parameter
from rclpy.qos import qos_profile_sensor_data

from search_course import FreeSpace, LIVE_MAP, length, offset

NS='/global_costmap/global_costmap/'
COST='/global_costmap/costmap'
SWITCHES=['obstacle_layer.footprint_clearing_enabled','static_layer.footprint_clearing_enabled']


class FootprintCheck:
    def __init__(self,node):
        self.polygon=None
        self.compare=os.getenv('LIMO_COMPARE_FOOTPRINT')=='1'
        self.get=node.create_client(GetParameters,NS+'get_parameters')
        self.set=node.create_client(SetParametersAtomically,NS+'set_parameters_atomically')
        node.create_subscription(PolygonStamped,'/global_costmap/published_footprint',
                                 self.observe,qos_profile_sensor_data)

    def observe(self,msg):
        if msg.header.frame_id!='map' or len(msg.polygon.points)!=4:
            raise RuntimeError('Invalid published footprint')
        self.polygon=msg

    def params(self,probe,settings,change):
        if change:
            request=SetParametersAtomically.Request(parameters=[
                Parameter(key,value=v).to_parameter_msg() for key,v in zip(SWITCHES,settings)])
            reply=self.set.call_async(request)
            probe.wait(reply.done,3,'footprint setting')
            outcome=reply.result().result
            if not outcome.successful:
                raise RuntimeError('Footprint setting rejected '+outcome.reason)
        reply=self.get.call_async(GetParameters.Request(names=SWITCHES+['footprint','footprint_padding']))
        probe.wait(reply.done,3,'footprint parameter readback')
        values=reply.result().values
        if [v.type for v in values]!=[1,1,4,3] or [v.bool_value for v in values[:2]]!=settings:
            raise RuntimeError('Unexpected footprint settings '+str(values))
        shape=np.asarray(json.loads(values[2].string_value),dtype=float)
        pad=values[3].double_value
        if (shape.shape!=(4,2) or not np.isfinite(shape).all() or
                not np.allclose(np.abs(shape),[.161,.11]) or len(set(map(tuple,shape)))!=4
                or not math.isclose(pad,.01)):
            raise RuntimeError('LM-003520 footprint or padding changed')
        return shape,pad

    def measure(self,probe,unit,log):
        probe.wait(lambda:self.get.service_is_ready() and self.set.service_is_ready()
                   and self.polygon is not None,5,'costmap footprint and parameter services')
        stages=[('Baseline',[False,False]),('Obstacle layer',[True,False]),('Both layers',[True,True])]
        report=dict(unit=unit,stages=[])
        anchor=None
        baseline=None
        for i,(name,settings) in enumerate(stages if self.compare else stages[-1:]):
            shape,pad=self.params(probe,settings,i>0)
            # Ignore a costmap update already in flight at the parameter change.
            before=probe.counts[COST]
            probe.wait(lambda:probe.counts[COST]>=before+(2 if i else 1) and probe.ready(),
                       7,'fresh settled costmap for '+name)
            home=probe.home()
            if home is None or abs(home[2])>.0001:
                raise RuntimeError('Stationary pose unavailable or rotated')
            msg=probe.maps[COST]
            grid=FreeSpace(msg)
            ts=msg.header.stamp
            if not 0<=time.time_ns()-(ts.sec*10**9+ts.nanosec)<2_000_000_000:
                raise RuntimeError('Stale costmap')
            poly=np.array([(p.x,p.y) for p in self.polygon.polygon.points])-home[:2]
            expected=shape+np.sign(shape)*pad
            if not np.allclose(sorted(map(tuple,poly)),sorted(map(tuple,expected)),atol=.0002):
                raise RuntimeError('Published footprint disagrees with configuration '+str(poly))
            pose=np.array([*home,grid.x,grid.y,grid.c,grid.s,grid.res,grid.w,grid.h])
            if anchor is None:
                anchor=pose
                log('footprint_geometry',body=shape.tolist(),padding_m=pad,published=poly.tolist())
            if not np.allclose(anchor,pose,atol=.0001,rtol=0) or abs(grid.s)>.0001 or grid.c<.99999:
                raise RuntimeError('Costmap alignment changed during measurement')
            x,y=grid.index(home)
            r=round(1.2/grid.res)
            cells=grid.cells[y-r:y+r+1,x-r:x+r+1].copy()
            if cells.shape!=(2*r+1,2*r+1):
                raise RuntimeError('Costmap does not cover footprint comparison area')
            ox=grid.x+(x-r)*grid.res-home[0]
            oy=grid.y+(y-r)*grid.res-home[1]
            report.update(origin=[ox,oy],resolution=grid.res,footprint=poly.tolist(),
                          body=shape.tolist(),padding_m=pad)
            # At 5 cm resolution cells intersecting the boundary are distinct
            # from obstacles entirely outside the polygon. Track both.
            row,col=np.indices(cells.shape)
            dx=np.abs(ox+(col+.5)*grid.res)
            dy=np.abs(oy+(row+.5)*grid.res)
            hx,hy=np.max(np.abs(poly),axis=0)
            exterior=(dx>hx+grid.res/2+1e-6)|(dy>hy+grid.res/2+1e-6)
            inner=(dx<=.161)&(dy<=.110)
            if baseline is None:
                baseline=cells
            was_hit=baseline==100
            lost=was_hit&(cells!=100)
            raw=FreeSpace(probe.maps[LIVE_MAP])
            slam=FreeSpace(probe.maps['/map'])
            border=(raw.w-slam.w)//2
            if (border<=0 or raw.h-slam.h!=2*border or raw.w-slam.w!=2*border
                    or not np.allclose([raw.x+border*raw.res,raw.y+border*raw.res,raw.res],
                                       [slam.x,slam.y,slam.res],rtol=0,atol=1e-6)
                    or not all((edge==-1).all() for edge in
                        (raw.cells[:border],raw.cells[-border:],raw.cells[:,:border],raw.cells[:,-border:]))):
                raise RuntimeError('Unverified border or inconsistent map alignment')
            def contains(poly,space):
                for point in poly+home[:2]:
                    j,k=space.index(point)
                    if not (0<=j<space.w and 0<=k<space.h):
                        return False
                return True
            if not contains(poly,raw):
                raise RuntimeError('Footprint outside planning grid')
            u,v=raw.index(home)
            if not 0<=u<raw.w or not 0<=v<raw.h:
                raise RuntimeError('No SLAM cell at robot reference')
            stage=dict(name=name,center=int(cells[r,r]),map_center=int(raw.cells[v,u]),
                       original_grid_contains_body=contains(poly,slam),unknown_border_cells=border,
                       obstacle_clearing=settings[0],static_clearing=settings[1],
                       occupied_in_body=int(((cells==100)&inner).sum()),
                       occupied_outside=int(((cells==100)&exterior).sum()),
                       retained_outside=int((was_hit&(cells==100)&exterior).sum()),
                       lost_outside=int((lost&exterior).sum()),
                       lost_boundary=int((lost&~exterior&~inner).sum()),
                       unknown_outside_to_free=int(((baseline==-1)&(cells==0)&exterior).sum()),
                       stamp_ns=ts.sec*10**9+ts.nanosec)
            if self.compare:
                # This is solely a ComputePathToPose probe, including when
                # the independent search policy cannot accept a viewpoint.
                if i==0:
                    report['home']=home
                    report['probe']=offset(home,home[2],.85)
                target=report['probe']
                gx,gy=grid.index(target)
                stage['probe_cost']=int(grid.cells[gy,gx])
                for leg,start,end in [('outbound',report['home'],target),('return',target,report['home'])]:
                    route=probe.path(start,end,name+' '+leg)
                    stage[leg+'_m']=round(length(route),3) if route else None
                probe.wait(probe.ready,3,'live inputs after planner probes')
            log('footprint_stage',**stage)
            report['stages'].append(dict(stage,cells=cells.tolist()))
        return report
