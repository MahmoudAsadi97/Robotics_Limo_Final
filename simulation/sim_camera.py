#!/usr/bin/env python3
"""Simulated camera driver: Gazebo's image -> the topics the Orbbec driver publishes on the robot.

Reads the Gazebo image straight from Gazebo transport (a raw 640 x 480 frame is too large to send
reliably over the UDP-only DDS setup the stack uses), encodes it as JPEG and publishes
/camera/color/image_raw/compressed and /camera/color/camera_info with the simulation stamp and the
frame camera_color_optical_frame. Intrinsics: the pinhole values of LM-003367's colour camera
(fx = fy = 488.771), principal point at the image centre, no distortion.
"""
import cv2
import numpy as np
import rclpy
from gz.msgs10.image_pb2 import Image
from gz.transport13 import Node as GzNode
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import CameraInfo, CompressedImage

FX = 488.771


def main():
    rclpy.init()
    node = rclpy.create_node('camera')
    jpeg = node.create_publisher(CompressedImage, '/camera/color/image_raw/compressed', qos_profile_sensor_data)
    info = node.create_publisher(CameraInfo, '/camera/color/camera_info', qos_profile_sensor_data)

    def on_image(msg):
        frame = np.frombuffer(msg.data, np.uint8).reshape(msg.height, msg.step // 3, 3)[:, :msg.width]
        ok, data = cv2.imencode('.jpg', cv2.cvtColor(frame, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 90])
        if not ok:
            return
        out = CompressedImage(format='jpeg', data=data.tobytes())
        out.header.stamp.sec, out.header.stamp.nanosec = msg.header.stamp.sec, msg.header.stamp.nsec
        out.header.frame_id = 'camera_color_optical_frame'
        jpeg.publish(out)
        ci = CameraInfo(width=msg.width, height=msg.height, distortion_model='plumb_bob', d=[0.0] * 5)
        ci.header = out.header
        cx, cy = msg.width / 2.0, msg.height / 2.0
        ci.k = [FX, 0.0, cx, 0.0, FX, cy, 0.0, 0.0, 1.0]
        ci.r = [1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0]
        ci.p = [FX, 0.0, cx, 0.0, 0.0, FX, cy, 0.0, 0.0, 0.0, 1.0, 0.0]
        info.publish(ci)

    gz = GzNode()
    if not gz.subscribe(Image, '/sim/camera/image', on_image):
        raise SystemExit('cannot subscribe to the Gazebo camera')
    rclpy.spin(node)


if __name__ == '__main__':
    main()
