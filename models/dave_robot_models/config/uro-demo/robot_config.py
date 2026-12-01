from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.conditions import IfCondition
from launch.substitutions import LaunchConfiguration, PathJoinSubstitution
from launch_ros.actions import Node
from launch_ros.substitutions import FindPackageShare

# Must match <topic> of the multibeam_sonar sensor in description/uro-demo/model.sdf.
# ROS topic names cannot contain '-', so this is not "uro-demo".
SONAR_TOPIC = "/model/uro_demo/multibeam_sonar"
# Must match <topic> of the DVL sensor in description/uro-demo/model.sdf.
DVL_TOPIC = "/model/uro_demo/nortek_dvl500_300/velocity"


def generate_launch_description():
    rviz = LaunchConfiguration("rviz")

    # sonar_image / sonar_image_raw are published on ROS directly by the sonar plugin,
    # so only the point cloud needs to be bridged from Gazebo transport.
    # DVL velocity data is published on ROS directly by the DVLBridge plugin,
    # so it does not need to be bridged from Gazebo transport.
    bridge = Node(
        package="ros_gz_bridge",
        executable="parameter_bridge",
        arguments=[
            "/clock@rosgraph_msgs/msg/Clock[gz.msgs.Clock",
            "/sensor/camera@sensor_msgs/msg/Image@gz.msgs.Image",
            "/sensor/camera_info@sensor_msgs/msg/CameraInfo@gz.msgs.CameraInfo",
            f"{SONAR_TOPIC}/point_cloud@sensor_msgs/msg/PointCloud2[gz.msgs.PointCloudPacked",
        ],
        output="screen",
    )

    # Bridge DVL GZ topic to a dedicated ROS pose topic for RViz visualization.
    # DVLBridge publishes dave_interfaces/msg/DVL on DVL_TOPIC; to avoid a type
    # collision, the PoseWithCovarianceStamped from the GZ auto-bridge is remapped
    # here to a separate /pose topic that RViz subscribes to instead.
    dvl_pose_bridge = Node(
        package="ros_gz_bridge",
        executable="parameter_bridge",
        arguments=[
            f"{DVL_TOPIC}@geometry_msgs/msg/PoseWithCovarianceStamped[gz.msgs.DVLVelocityTracking",
        ],
        ros_arguments=[
            "--remap",
            f"{DVL_TOPIC}:={DVL_TOPIC.rsplit('/', 1)[0]}/pose",
        ],
        output="screen",
    )

    # frame_id of the sonar messages is the sensor scoped name
    tf_node = Node(
        package="tf2_ros",
        executable="static_transform_publisher",
        arguments=[
            "--frame-id",
            "world",
            "--child-frame-id",
            "uro-demo/sonar_link/multibeam_sonar",
        ],
    )

    # Fallback for cases where frame_id is derived from model.sdf name.
    tf_node_fallback = Node(
        package="tf2_ros",
        executable="static_transform_publisher",
        arguments=[
            "--frame-id",
            "world",
            "--child-frame-id",
            "sensor_test_rov/sonar_link/multibeam_sonar",
        ],
    )

    # TF for DVL sensor
    tf_dvl_node = Node(
        package="tf2_ros",
        executable="static_transform_publisher",
        arguments=[
            "--frame-id",
            "world",
            "--child-frame-id",
            "uro-demo/dvl_link/nortek_dvl500_300",
        ],
    )

    # Fallback TF for DVL (model.sdf name variant)
    tf_dvl_node_fallback = Node(
        package="tf2_ros",
        executable="static_transform_publisher",
        arguments=[
            "--frame-id",
            "world",
            "--child-frame-id",
            "sensor_test_rov/dvl_link/nortek_dvl500_300",
        ],
    )

    rviz_node = Node(
        package="rviz2",
        executable="rviz2",
        arguments=[
            "-d",
            PathJoinSubstitution(
                [
                    FindPackageShare("dave_robot_models"),
                    "config",
                    "uro-demo",
                    "uro_demo.rviz",
                ]
            ),
        ],
        parameters=[{"use_sim_time": True}],
        condition=IfCondition(rviz),
    )

    return LaunchDescription(
        [
            DeclareLaunchArgument(
                "namespace",
                default_value="uro-demo",
                description="Robot namespace",
            ),
            DeclareLaunchArgument(
                "rviz",
                default_value="true",
                description="Open RViz with the sensor displays (camera, sonar, DVL)",
            ),
            bridge,
            dvl_pose_bridge,
            tf_node,
            tf_node_fallback,
            tf_dvl_node,
            tf_dvl_node_fallback,
            rviz_node,
        ]
    )
