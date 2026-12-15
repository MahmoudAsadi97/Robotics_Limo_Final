"""Loopback-only monitor for real ROS camera, map, laser, odometry and mission topics."""
import argparse
import json
import math
import os
from pathlib import Path
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer

import cv2
import numpy as np
import rclpy
from cv_bridge import CvBridge
from rclpy.qos import QoSProfile,QoSDurabilityPolicy,QoSReliabilityPolicy
from sensor_msgs.msg import Image, LaserScan, CompressedImage
from nav_msgs.msg import OccupancyGrid, Odometry, Path as RosPath
from std_msgs.msg import String
from box_tag import identify
from course_sensors import sensor_lease
from view_grid import GridPlan

HERE=Path(__file__).resolve().parent
TYPES={'camera':(Image,'sensor_msgs/msg/Image'),'map':(OccupancyGrid,'nav_msgs/msg/OccupancyGrid'),
       'boxoverlay':(CompressedImage,'sensor_msgs/msg/CompressedImage'),
       'scan':(LaserScan,'sensor_msgs/msg/LaserScan'),'odom':(Odometry,'nav_msgs/msg/Odometry'),
       'plan':(RosPath,'nav_msgs/msg/Path'),'mission':(String,'std_msgs/msg/String')}
lock=threading.Lock()
# Direct camera and scanner prechecks require both devices to be free.
direct_sensor_lock=threading.Lock()
latest={}
choices={}
frames={}
browser_seen=0.
grid_plan=GridPlan()


def encode(extension,image):
    ok,encoded=cv2.imencode(extension,image)
    if not ok:
        raise ValueError('image encoding failed')
    return encoded.tobytes()


def redraw_path():
    if grid_plan.base is None:
        return
    img,label=grid_plan.render()
    payload=encode('.png',img)
    with lock:
        if 'map' in latest:
            latest['map'].update(navigation_path=label,image_revision=time.monotonic())
            frames['map']=payload


def receive(role,topic,msg):
    now=time.monotonic()
    with lock:
        if role=='camera' and now-latest.get(role,{}).get('received',0)<.18:
            return
    frame=None
    header=getattr(msg,'header',None)
    info={'topic':topic,'frame':header.frame_id if header else '', 'received':now}
    if header:
        info['stamp']=round(header.stamp.sec+header.stamp.nanosec/1e9,3)
    if role=='camera':
        if isinstance(msg,CompressedImage):
            bgr=cv2.imdecode(np.frombuffer(msg.data,dtype=np.uint8),cv2.IMREAD_COLOR)
            if bgr is None:
                raise ValueError('invalid compressed frame')
        else:
            bgr=CvBridge().imgmsg_to_cv2(msg,desired_encoding='bgr8').copy()
        tag=identify(cv2.cvtColor(bgr,cv2.COLOR_BGR2RGB))
        if tag['status']=='identified':
            cv2.polylines(bgr,[np.int32(tag['corners_px'])],True,(0,240,100),3)
        info.update(box_marker=tag['status'],dimensions=[bgr.shape[1],bgr.shape[0]])
        frame=encode('.jpg',bgr)
    elif role=='boxoverlay':
        if msg.format.lower() not in ('jpeg', 'jpg'):
            raise ValueError('unsupported box overlay format')
        frame=bytes(msg.data)
    elif role=='map':
        w,h=msg.info.width,msg.info.height
        grid_plan.set_grid(msg)
        img,label=grid_plan.render()
        frame=encode('.png',img)
        info.update(navigation_path=label,dimensions=[w,h],resolution_m=msg.info.resolution,
                    origin_xy=[msg.info.origin.position.x,msg.info.origin.position.y])
    elif role=='scan':
        img=np.full((420,420,3),245,np.uint8)
        valid=[]
        for i,v in enumerate(msg.ranges):
            if math.isfinite(v) and msg.range_min<=v<=msg.range_max:
                a=msg.angle_min+i*msg.angle_increment
                valid.append((v,a))
                if v<=4:
                    cv2.circle(img,(210-round(50*v*math.sin(a)),210-round(50*v*math.cos(a))),2,(70,75,60),-1)
        cv2.arrowedLine(img,(210,210),(210,193),(20,120,190),2)
        frame=encode('.png',img)
        info.update(valid=len(valid),beams=len(msg.ranges),nearest_m=round(min(valid)[0],3) if valid else None)
    elif role=='odom':
        p=msg.pose.pose.position
        info.update(x_m=round(p.x,3),y_m=round(p.y,3),linear_m_s=round(msg.twist.twist.linear.x,3),
                    angular_rad_s=round(msg.twist.twist.angular.z,3))
    elif role=='plan':
        info['poses']=len(msg.poses)
        grid_plan.path=msg if len(msg.poses)<=2048 else None
        redraw_path()
    else:
        info['state']=msg.data[:200]
    with lock:
        latest[role]=info
        if frame is not None:
            frames[role]=frame


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        from view_actions import detect, local_map, nearest_overlay
        from nearest_box import capture_pair
        role={'/detect':'detection','/local-map':'localmap','/nearest':'nearest'}.get(self.path)
        if not role or self.headers.get('X-Limo-Action')!='observe':
            self.send_error(403)
            return
        with lock:
            if latest.get(role,{}).get('working'):
                self.send_error(409)
                return
            if role=='nearest' and choices.get('camera',{}).get('available'):
                self.send_error(409,'A ROS camera is active')
                return
            if (role in ('nearest','detection') and any(latest.get(k,{}).get('working') for k in ('nearest','detection'))):
                self.send_error(409,'Detector in use')
                return
            source=frames.get('camera')
            camera=dict(latest.get('camera',{}))
            if role=='detection' and choices.get('boxoverlay',{}).get('available'):
                self.send_error(409,'Use the live box detections panel')
                return
            if role=='detection' and (not source or time.monotonic()-camera['received']>15):
                self.send_error(409,'Wait for a fresh camera frame')
                return
            if role=='localmap' and choices.get('scan',{}).get('available'):
                self.send_error(409,'Use the active ROS scan panel')
                return
            latest[role]=dict(received=time.monotonic(),working=True)
            frames.pop(role,None)
        def work():
            try:
                if role=='localmap':
                    with direct_sensor_lock, sensor_lease():
                        img,info=local_map()
                elif role=='nearest':
                    with direct_sensor_lock, sensor_lease():
                        started=time.monotonic()
                        pair=capture_pair()
                    img,info=nearest_overlay(pair)
                    info['observation_elapsed_s']=round(time.monotonic()-started,2)
                else:
                    img,info=detect(source)
                    info['camera_frame_age_at_completion_s']=round(time.monotonic()-camera['received'],2)
                payload=encode('.png' if role=='localmap' else '.jpg',img)
                with lock:
                    latest[role]=dict(info,received=time.monotonic(),working=False)
                    frames[role]=payload
            except Exception as e:
                with lock:
                    latest[role]=dict(received=time.monotonic(),working=False,error=str(e))
        threading.Thread(target=work,daemon=True).start()
        self.send_response(202)
        self.end_headers()

    def do_GET(self):
        path=self.path.split('?')[0]
        global browser_seen
        if path=='/' or (path=='/state' and self.headers.get('X-Limo-View')=='open'):
            browser_seen=time.monotonic()
        if path=='/':
            content=(HERE/'live_view.html').read_bytes()
            mime='text/html; charset=utf-8'
        elif path=='/state':
            with lock:
                content=json.dumps(dict(domain=os.getenv('ROS_DOMAIN_ID','0'),topics=choices,
                    streams={k:dict(v,age_s=round(time.monotonic()-v['received'],2)) for k,v in latest.items()})).encode()
            mime='application/json'
        elif path in ('/camera','/boxoverlay','/map','/scan','/detection','/localmap','/nearest'):
            with lock:
                content=frames.get(path[1:])
            if content is None:
                self.send_error(404)
                return
            mime='image/jpeg' if path in ('/camera','/boxoverlay','/detection','/nearest') else 'image/png'
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header('Content-Type',mime)
        self.send_header('Content-Length',str(len(content)))
        self.send_header('Cache-Control','no-store')
        self.end_headers()
        try:
            self.wfile.write(content)
        except (BrokenPipeError,ConnectionResetError):
            pass

    def log_message(self,*args):
        pass


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--snapshot',action='store_true',help='refresh the free Dabai while a browser is open and there is no ROS camera publisher')
    parser.add_argument('--port',type=int,default=8766)
    parser.add_argument('--domain',type=int)
    for role in TYPES:
        parser.add_argument('--'+role)
    args=parser.parse_args()
    if args.domain is not None:
        os.environ['ROS_DOMAIN_ID']=str(args.domain)
    rclpy.init()
    node=rclpy.create_node('limo_readonly_view')
    subs={}
    def discover():
        # A readiness probe contributes subscriptions, but supplies no sensor data.
        topics={name: types for name,types in node.get_topic_names_and_types()
                if node.count_publishers(name)>0}
        for role,(cls,typ) in TYPES.items():
            specified=getattr(args,role)
            options=sorted(t for t,ts in topics.items() if typ in ts)
            if role=='camera':
                options=[t for t in options if not any(w in t.lower() for w in ('depth','infra','/ir/','disparity'))]
                if not options or specified:
                    options+=[t for t,ts in topics.items() if 'sensor_msgs/msg/CompressedImage' in ts and 'depth' not in t.lower() and '/mission/' not in t]
            if role=='boxoverlay':
                options=[t for t in options if t=='/mission/box_overlay/compressed']
            if role=='mission':
                options=[t for t in options if t.endswith('/mission/state') or t==specified]
            if role=='map':
                options=[t for t in options if t.endswith('/map') or t==specified]
            if role=='plan' and not specified:
                options=[t for t in options if t.endswith('/plan')]
            topic=specified if specified in options else options[0] if not specified and len(options)==1 else None
            with lock:
                choices[role]=dict(selected=topic,available=options)
            if role in subs and topic!=subs[role][0]:
                node.destroy_subscription(subs.pop(role)[1])
                with lock:
                    latest.pop(role,None); frames.pop(role,None)
                if role=='map':
                    grid_plan.base=grid_plan.info=None
                if role=='plan':
                    grid_plan.path=None
                    redraw_path()
            if topic is None or role in subs:
                continue
            if role=='camera' and 'sensor_msgs/msg/CompressedImage' in topics[topic]:
                cls=CompressedImage
            qos=QoSProfile(depth=1,reliability=QoSReliabilityPolicy.BEST_EFFORT)
            if role=='map' or topic.startswith('/course_dashboard/'):
                pubs=node.get_publishers_info_by_topic(topic)
                if pubs and all(p.qos_profile.durability==QoSDurabilityPolicy.TRANSIENT_LOCAL for p in pubs):
                    qos.durability=QoSDurabilityPolicy.TRANSIENT_LOCAL
            def handle(msg,key=role,name=topic):
                try:
                    receive(key,name,msg)
                except (ValueError,TypeError,cv2.error) as e:
                    node.get_logger().warn(str(e))
            subs[role]=(topic,node.create_subscription(cls,topic,handle,qos))
    node.create_timer(1.,discover)
    http=ThreadingHTTPServer(('127.0.0.1',args.port),Handler)
    threading.Thread(target=http.serve_forever,daemon=True).start()
    if args.snapshot:
        def preview():
            from box_observe import camera_frame
            first=True
            while rclpy.ok():
                if first or time.monotonic()-browser_seen < 3:
                    first=False
                    try:
                        with direct_sensor_lock:
                            with lock:
                                busy=bool(choices.get('camera',{}).get('available')) or latest.get('localmap',{}).get('working')
                            if not busy:
                                with sensor_lease():
                                    raw,record=camera_frame()
                        if not busy:
                            bgr=cv2.cvtColor(np.frombuffer(raw,np.uint8).reshape((480,640,3)),cv2.COLOR_RGB2BGR)
                            jpg=encode('.jpg',bgr)
                            with lock:
                                if not choices.get('camera',{}).get('available'):
                                    latest['camera']=dict(topic='direct Dabai · periodic snapshots',captured_utc=record['after'],
                                                         received=time.monotonic(),dimensions=[640,480])
                                    frames['camera']=jpg
                            print('Real camera frame received; released camera.',flush=True)
                    except Exception as error:
                        print('Direct preview unavailable: '+str(error),file=sys.stderr,flush=True)
                time.sleep(2)
        threading.Thread(target=preview,daemon=True).start()
    print(f'Viewer http://127.0.0.1:{args.port} on ROS domain {os.getenv("ROS_DOMAIN_ID","0")}',flush=True)
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        http.shutdown()
        http.server_close()
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__=='__main__':
    main()
