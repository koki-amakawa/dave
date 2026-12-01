#!/usr/bin/env python3
"""Publish DVL velocity as Odometry and a scaled RViz arrow marker."""
from math import sqrt

import rclpy
from geometry_msgs.msg import Point
from rclpy.node import Node
from dave_interfaces.msg import DVL
from nav_msgs.msg import Odometry
from visualization_msgs.msg import Marker


class DvlToOdometry(Node):
    def __init__(self):
        super().__init__("dvl_to_odometry")
        self.declare_parameter("dvl_topic", "/dvl/velocity")
        self.declare_parameter("odom_topic", "/dvl/odometry")
        self.declare_parameter("marker_topic", "/dvl/velocity_marker")
        self.declare_parameter("velocity_scale", 10.0)

        dvl_topic = self.get_parameter("dvl_topic").get_parameter_value().string_value
        odom_topic = self.get_parameter("odom_topic").get_parameter_value().string_value
        marker_topic = self.get_parameter("marker_topic").get_parameter_value().string_value
        self._velocity_scale = (
            self.get_parameter("velocity_scale").get_parameter_value().double_value
        )
        if self._velocity_scale <= 0.0:
            raise ValueError("velocity_scale must be greater than zero")

        self._odom_pub = self.create_publisher(Odometry, odom_topic, 10)
        self._marker_pub = self.create_publisher(Marker, marker_topic, 10)
        self.create_subscription(DVL, dvl_topic, self._callback, 10)
        self.get_logger().info(
            f"DVL: {dvl_topic} -> {odom_topic}, marker={marker_topic}, "
            f"velocity_scale={self._velocity_scale:g}"
        )

    def _callback(self, msg: DVL) -> None:
        odom = Odometry()
        odom.header = msg.header
        odom.child_frame_id = msg.header.frame_id
        odom.twist = msg.velocity  # geometry_msgs/TwistWithCovariance
        self._odom_pub.publish(odom)

        linear = msg.velocity.twist.linear
        speed = sqrt(linear.x**2 + linear.y**2 + linear.z**2)

        marker = Marker()
        marker.header = msg.header
        marker.ns = "dvl_velocity"
        marker.id = 0
        marker.type = Marker.ARROW
        marker.action = Marker.ADD
        marker.color.r = 1.0
        marker.color.g = 0.1
        marker.color.b = 0.0
        marker.color.a = 1.0
        marker.scale.x = 0.05  # shaft diameter
        marker.scale.y = 0.10  # head diameter
        marker.scale.z = 0.20  # head length
        marker.lifetime.sec = 1
        marker.lifetime.nanosec = 0
        marker.points = [
            Point(),
            Point(
                x=linear.x * self._velocity_scale,
                y=linear.y * self._velocity_scale,
                z=linear.z * self._velocity_scale,
            ),
        ]

        # Avoid an invalid/ambiguous zero-length arrow while preserving the
        # original velocity values in the Odometry message.
        if speed == 0.0:
            marker.action = Marker.DELETE

        self._marker_pub.publish(marker)


def main():
    rclpy.init()
    node = DvlToOdometry()
    try:
        rclpy.spin(node)
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
