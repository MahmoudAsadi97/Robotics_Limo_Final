#!/usr/bin/env python3
"""Read-only: list every topic with its type, publishers and subscribers. Creates no publisher.

    ROS_DOMAIN_ID=16 OUT=~/motion-checks bash code/run_in_stack.sh code/motion_check/list_topics.py
"""
import sys
import time


def main(wait_s=5.0):
    import rclpy
    rclpy.init()
    node = rclpy.create_node('topic_inventory')
    try:
        end = time.monotonic() + wait_s
        while time.monotonic() < end:
            rclpy.spin_once(node, timeout_sec=0.1)
        for name, types in sorted(node.get_topic_names_and_types()):
            pubs = sorted(i.node_name for i in node.get_publishers_info_by_topic(name))
            subs = sorted(i.node_name for i in node.get_subscriptions_info_by_topic(name) if i.node_name != node.get_name())
            print(f'{name}  [{", ".join(types)}]\n    pub: {pubs}\n    sub: {subs}')
    finally:
        node.destroy_node()
        rclpy.try_shutdown() if hasattr(rclpy, 'try_shutdown') else rclpy.shutdown()


if __name__ == '__main__':
    sys.exit(main(float(sys.argv[1]) if len(sys.argv) > 1 else 5.0))
