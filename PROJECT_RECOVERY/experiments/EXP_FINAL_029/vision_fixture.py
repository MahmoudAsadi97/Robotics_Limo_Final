"""Loopback-only source for a synthetic end-to-end test of the resident RGB-D observer."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time

assert os.environ.get('ROS_LOCALHOST_ONLY')=='1' and os.environ.get('ROS_DOMAIN_ID')=='98'
assert not os.environ.get('ROS_DISCOVERY_SERVER')
import rclpy
from sensor_msgs.msg import CameraInfo,Image
from std_msgs.msg import String

def main():
    rclpy.init()
    node=rclpy.create_node('private_rgbd_fixture')
    pubs=[node.create_publisher(t,name,1) for t,name in [(Image,'/camera/color/image_raw'),(Image,'/camera/depth/image_raw'),
                                                        (CameraInfo,'/camera/color/camera_info')]]
    samples=[]
    def record(m):
        d=json.loads(m.data)
        if 'error' in d or d['points']!=[]: raise ValueError(d)
        samples.append(round((node.get_clock().now().nanoseconds-d['stamp_ns'])*1e-6,1))
    node.create_subscription(String,'/mission/box_observations',record,1)
    rgb=Image(encoding='rgb8',height=480,width=640,step=1920,data=bytes(640*480*3))
    depth=Image(encoding='16UC1',height=480,width=640,step=1280,data=b'\xe8\x03'*(640*480))
    info=CameraInfo(width=640,height=480,k=[500.,0.,320.,0.,500.,240.,0.,0.,1.])
    worker=Path(__file__).resolve().parents[3]/'testing/integration/final_vision.py'
    process=subprocess.Popen([sys.executable,'-B',str(worker)])
    try:
        until=time.monotonic()+80
        while len(samples)<8 and time.monotonic()<until:
            if process.poll() is not None: raise RuntimeError('observer exited')
            ts=node.get_clock().now().to_msg()
            for pub,msg in zip(pubs,[rgb,depth,info]):
                msg.header.stamp=ts; msg.header.frame_id='fixture_color_optical'
                pub.publish(msg)
            end=time.monotonic()+.1
            while time.monotonic()<end: rclpy.spin_once(node,timeout_sec=.005)
        if len(samples)<8: raise RuntimeError('too few ROS output messages')
        print(json.dumps(dict(input='synthetic synchronized black RGB and uniform depth',
                              frame_to_ROS_receipt_ms=samples,physical_wheel_commands=0)))
    finally:
        process.send_signal(2)
        try: process.wait(timeout=12)
        except subprocess.TimeoutExpired: process.terminate(); process.wait(timeout=5)
        node.destroy_node()
        rclpy.shutdown()
if __name__=='__main__': main()
