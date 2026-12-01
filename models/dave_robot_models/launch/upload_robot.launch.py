import os
import re
import tempfile

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import (
    DeclareLaunchArgument,
    IncludeLaunchDescription,
    LogInfo,
    OpaqueFunction,
    RegisterEventHandler,
)
from launch.conditions import IfCondition
from launch.event_handlers import OnProcessExit
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration, PathJoinSubstitution
from launch_ros.actions import Node
from launch_ros.substitutions import FindPackageShare


def apply_sonar_lite(sdf_text):
    """Reduce multibeam sonar load: fewer ray casts, smaller CUDA batch, no GUI visual."""
    sdf_text = re.sub(r"<beams>\d+</beams>", "<beams>256</beams>", sdf_text)
    sdf_text = re.sub(r"<rays>\d+</rays>", "<rays>30</rays>", sdf_text)
    sdf_text = re.sub(r"<raySkips>\d+</raySkips>", "<raySkips>1</raySkips>", sdf_text)
    sdf_text = re.sub(
        r'(<sensor\s+name="multibeam_sonar"[^>]*>[\s\S]*?)<visualize>\s*true\s*</visualize>',
        r"\1<visualize>false</visualize>",
        sdf_text,
    )
    return sdf_text


def remove_camera_sensor(sdf_text):
    """Strip the camera sensor block from the model SDF."""
    return re.sub(r'[ \t]*<sensor\s+name="camera"[\s\S]*?</sensor>\n?', "", sdf_text)


def remove_sonar_sensor(sdf_text):
    """Strip the multibeam sonar sensor block from the model SDF."""
    return re.sub(
        r'[ \t]*<sensor\s+name="multibeam_sonar"[\s\S]*?</sensor>\n?', "", sdf_text
    )


def set_sonar_rate(sdf_text, rate):
    """Override the multibeam sonar update_rate."""
    return re.sub(
        r'(<sensor\s+name="multibeam_sonar"[\s\S]*?)<update_rate>[^<]*</update_rate>',
        rf"\1<update_rate>{rate}</update_rate>",
        sdf_text,
    )


def remove_dvl_sensor(sdf_text):
    """Strip the DVL link, joint, and bridge plugin from the model SDF."""
    sdf_text = re.sub(
        r'[ \t]*<!-- DVL Link -->[ \t]*\n[ \t]*<link name="dvl_link">[\s\S]*?</link>\n?',
        "",
        sdf_text,
    )
    sdf_text = re.sub(
        r'[ \t]*<joint name="dvl_joint"[^>]*>[\s\S]*?</joint>\n?',
        "",
        sdf_text,
    )
    sdf_text = re.sub(
        r'[ \t]*<plugin[\s\S]*?filename="DVLBridge"[\s\S]*?</plugin>\n?',
        "",
        sdf_text,
    )
    return sdf_text


def set_dvl_beam_visualization(sdf_text, enabled):
    """Enable or disable DVL beam visualization (water mass and bottom mode rays)."""
    enabled_text = "true" if enabled else "false"
    sensor_match = re.search(
        r'(<sensor\s[^>]*gz:type="dvl"[\s\S]*?</sensor>)', sdf_text
    )
    if not sensor_match:
        return sdf_text
    sensor_text = re.sub(
        r"<visualize>[^<]*</visualize>",
        f"<visualize>{enabled_text}</visualize>",
        sensor_match.group(1),
    )
    return sdf_text[: sensor_match.start()] + sensor_text + sdf_text[sensor_match.end():]
def set_sonar_beam_visualization(sdf_text, enabled):
    """Enable or disable Gazebo beam/ray visualization for the sonar."""
    enabled_text = "true" if enabled else "false"
    sensor_match = re.search(
        r'(<sensor\s+name="multibeam_sonar"[\s\S]*?</sensor>)', sdf_text
    )
    if not sensor_match:
        return sdf_text

    sensor_text = sensor_match.group(1)
    if re.search(r"<beamVisualization>[^<]*</beamVisualization>", sensor_text):
        sensor_text = re.sub(
            r"<beamVisualization>[^<]*</beamVisualization>",
            f"<beamVisualization>{enabled_text}</beamVisualization>",
            sensor_text,
        )
    elif re.search(r"<spec>", sensor_text):
        sensor_text = sensor_text.replace(
            "<spec>",
            f"<spec>\n                        <beamVisualization>{enabled_text}</beamVisualization>",
            1,
        )

    return sdf_text[: sensor_match.start()] + sensor_text + sdf_text[sensor_match.end():]


def apply_m750d_spec(sdf_text):
    """Match the multibeam sonar to an Oculus M750d (HF mode, 30 m range).

    - 1.2 MHz, 20 deg vertical FOV, 30 m max range
    - bandwidth 9300 Hz -> 372 range samples at ~80.6 mm, matching the
      range sampling observed in recorded M750d ping data
    - 256 non-equiangular beams from the recorded bearing table; the
      equiangular rendered columns are remapped onto them by the plugin
    """
    sdf_text = re.sub(
        r"<sonarFreq>[^<]*</sonarFreq>", "<sonarFreq>1.2e6</sonarFreq>", sdf_text
    )
    sdf_text = re.sub(
        r"<verticalFOV>[^<]*</verticalFOV>", "<verticalFOV>20</verticalFOV>", sdf_text
    )
    sdf_text = re.sub(
        r"<bandwidth>[^<]*</bandwidth>", "<bandwidth>9300</bandwidth>", sdf_text
    )
    sdf_text = re.sub(
        r"<maxDistance>[^<]*</maxDistance>", "<maxDistance>30</maxDistance>", sdf_text
    )
    sdf_text = re.sub(
        r"(<vertical>[\s\S]*?<min_angle>)[^<]*(</min_angle>)",
        r"\g<1>-0.1745329\g<2>",
        sdf_text,
    )
    sdf_text = re.sub(
        r"(<vertical>[\s\S]*?<max_angle>)[^<]*(</max_angle>)",
        r"\g<1>0.1745329\g<2>",
        sdf_text,
    )
    sdf_text = re.sub(r"(<range>[\s\S]*?<max>)[^<]*(</max>)", r"\g<1>30.0\g<2>", sdf_text)

    bearings_file = os.path.join(
        get_package_share_directory("dave_robot_models"),
        "config",
        "sonar_specs",
        "oculus_m750d_bearings.csv",
    )
    with open(bearings_file, "r") as f:
        bearings = ",".join(
            line.strip() for line in f if line.strip() and not line.startswith("#")
        )
    return sdf_text.replace(
        "<spec>",
        f"<spec>\n                        <beamBearingsDeg>{bearings}</beamBearingsDeg>",
        1,
    )


def launch_setup(context, *args, **kwargs):
    use_sim_time = LaunchConfiguration("use_sim_time")
    namespace = LaunchConfiguration("namespace")
    x = LaunchConfiguration("x")
    y = LaunchConfiguration("y")
    z = LaunchConfiguration("z")
    roll = LaunchConfiguration("roll")
    pitch = LaunchConfiguration("pitch")
    yaw = LaunchConfiguration("yaw")
    use_ned_frame = LaunchConfiguration("use_ned_frame")
    use_teleop = LaunchConfiguration("use_teleop")
    use_web_joystick = LaunchConfiguration("use_web_joystick")
    joystick_ws_host = LaunchConfiguration("joystick_ws_host")
    joystick_ws_port = LaunchConfiguration("joystick_ws_port")
    zoom_camera = LaunchConfiguration("zoom_camera")
    zoom_camera_delay = LaunchConfiguration("zoom_camera_delay")
    open_qgc = LaunchConfiguration("open_qgc")
    open_virtual_joystick = LaunchConfiguration("open_virtual_joystick")
    virtual_joystick_url = LaunchConfiguration("virtual_joystick_url")
    ui_launch_delay = LaunchConfiguration("ui_launch_delay")

    model_name = namespace.perform(context)
    description_file = os.path.join(
        get_package_share_directory("dave_robot_models"),
        "description",
        model_name,
        "model.sdf",
    )

    sonar_lite = LaunchConfiguration("sonar_lite").perform(context) == "true"
    use_camera = LaunchConfiguration("use_camera").perform(context) == "true"
    use_sonar = LaunchConfiguration("use_sonar").perform(context) == "true"
    sonar_rate = LaunchConfiguration("sonar_rate").perform(context).strip()
    if sonar_rate:
        float(sonar_rate)  # fail fast on a non-numeric value
    use_dvl = LaunchConfiguration("use_dvl").perform(context) == "true"
    dvl_visualize = LaunchConfiguration("dvl_visualize").perform(context).lower() == "true"
    sonar_spec = LaunchConfiguration("sonar_spec").perform(context).strip().lower()
    if sonar_spec not in ("", "default", "m750d"):
        raise ValueError(f"Unsupported sonar_spec '{sonar_spec}'; use 'default' or 'm750d'")
    sonar_beam_visualize = (
        LaunchConfiguration("sonar_beam_visualize").perform(context).lower() == "true"
    )

    # Apply launch-time SDF transforms; spawn the original file when none are needed
    if (
        sonar_lite
        or not use_camera
        or not use_sonar
        or sonar_rate
        or sonar_spec == "m750d"
        or sonar_beam_visualize
        or not use_dvl
        or dvl_visualize
    ):
        with open(description_file, "r") as f:
            sdf_text = f.read()
        if not use_camera:
            sdf_text = remove_camera_sensor(sdf_text)
        if not use_sonar:
            sdf_text = remove_sonar_sensor(sdf_text)
        else:
            if sonar_spec == "m750d":
                sdf_text = apply_m750d_spec(sdf_text)
            if sonar_lite:
                sdf_text = apply_sonar_lite(sdf_text)
            if sonar_rate:
                sdf_text = set_sonar_rate(sdf_text, sonar_rate)
        if not use_dvl:
            sdf_text = remove_dvl_sensor(sdf_text)
        else:
            sdf_text = set_dvl_beam_visualization(sdf_text, dvl_visualize)
            sdf_text = set_sonar_beam_visualization(sdf_text, sonar_beam_visualize)
        tuned_file = os.path.join(
            tempfile.gettempdir(), f"{model_name}_tuned_model.sdf"
        )
        with open(tuned_file, "w") as f:
            f.write(sdf_text)
        description_file = tuned_file

    tf2_spawner = Node(
        package="tf2_ros",
        executable="static_transform_publisher",
        name="world_to_world_ned",
        arguments=[
            "--roll",
            "1.57",
            "--yaw",
            "3.14",
            "--frame_id",
            "world",
            "--child_frame_id",
            "world_ned",
        ],
        output="both",
        condition=IfCondition(use_ned_frame),
        parameters=[{"use_sim_time": use_sim_time}],
    )

    gz_spawner = Node(
        package="ros_gz_sim",
        executable="create",
        arguments=[
            "-name",
            namespace,
            "-file",
            description_file,
            "-x",
            x,
            "-y",
            y,
            "-z",
            z,
            "-R",
            roll,
            "-P",
            pitch,
            "-Y",
            yaw,
        ],
        output="both",
        parameters=[{"use_sim_time": use_sim_time}],
    )

    # Include robot_config.py based on the model name
    robot_config = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            [
                PathJoinSubstitution(
                    [
                        FindPackageShare("dave_robot_models"),
                        "config",
                        namespace,
                        "robot_config.py",
                    ]
                )
            ]
        ),
        launch_arguments={
            "namespace": namespace,
            "use_teleop": use_teleop,
            "use_web_joystick": use_web_joystick,
            "joystick_ws_host": joystick_ws_host,
            "joystick_ws_port": joystick_ws_port,
            "zoom_camera": zoom_camera,
            "zoom_camera_delay": zoom_camera_delay,
            "open_qgc": open_qgc,
            "open_virtual_joystick": open_virtual_joystick,
            "virtual_joystick_url": virtual_joystick_url,
            "ui_launch_delay": ui_launch_delay,
        }.items(),
    )

    event_handlers = [
        RegisterEventHandler(
            OnProcessExit(
                target_action=gz_spawner,
                on_exit=[LogInfo(msg="Robot Model Uploaded"), robot_config],
            )
        )
    ]

    return [tf2_spawner, gz_spawner] + event_handlers


def generate_launch_description():
    args = [
        DeclareLaunchArgument(
            "gui",
            default_value="true",
            description="Flag to indicate whether to use simulation",
        ),
        DeclareLaunchArgument(
            "use_sim_time",
            default_value="true",
            description="Flag to indicate whether to use sim time",
        ),
        DeclareLaunchArgument(
            "namespace",
            default_value="bluerov2",
            description="Namespace",
        ),
        DeclareLaunchArgument(
            "x",
            default_value="0",
            description="Initial x position",
        ),
        DeclareLaunchArgument(
            "y",
            default_value="0",
            description="Initial y position",
        ),
        DeclareLaunchArgument(
            "z",
            default_value="0.0",
            description="Initial z position",
        ),
        DeclareLaunchArgument(
            "roll",
            default_value="0.0",
            description="Initial roll",
        ),
        DeclareLaunchArgument(
            "pitch",
            default_value="0.0",
            description="Initial pitch",
        ),
        DeclareLaunchArgument(
            "yaw",
            default_value="0.0",
            description="Initial yaw",
        ),
        DeclareLaunchArgument(
            "use_ned_frame",
            default_value="false",
            description="Use North-East-Down frame",
        ),
        DeclareLaunchArgument(
            "use_teleop",
            default_value="true",
            description="Launch BlueROV teleop nodes",
        ),
        DeclareLaunchArgument(
            "use_web_joystick",
            default_value="true",
            description="Launch websocket joystick bridge",
        ),
        DeclareLaunchArgument(
            "joystick_ws_host",
            default_value="0.0.0.0",
            description="Bind host for websocket joystick bridge",
        ),
        DeclareLaunchArgument(
            "joystick_ws_port",
            default_value="8765",
            description="Bind port for websocket joystick bridge",
        ),
        DeclareLaunchArgument(
            "open_qgc",
            default_value="false",
            description="Launch QGroundControl",
        ),
        DeclareLaunchArgument(
            "open_virtual_joystick",
            default_value="false",
            description="Open the virtual joystick page in Firefox",
        ),
        DeclareLaunchArgument(
            "virtual_joystick_url",
            default_value=(
                "https://raw.githubusercontent.com/IOES-Lab/dave/"
                "refs/heads/ros2/extras/virtual_joystick.html"
            ),
            description="URL for the virtual joystick page",
        ),
        DeclareLaunchArgument(
            "ui_launch_delay",
            default_value="2.0",
            description="Delay (seconds) before launching QGC/Firefox",
        ),
        DeclareLaunchArgument(
            "zoom_camera",
            default_value="false",
            description="Zoom the GUI camera after launch",
        ),
        DeclareLaunchArgument(
            "zoom_camera_delay",
            default_value="2.0",
            description="Delay (seconds) before moving the GUI camera",
        ),
        DeclareLaunchArgument(
            "sonar_lite",
            default_value="true",
            description=(
                "Lighten the multibeam sonar at launch time "
                "(fewer beams/rays, visualization off)"
            ),
        ),
        DeclareLaunchArgument(
            "use_camera",
            default_value="true",
            description="Enable the camera sensor on the robot model",
        ),
        DeclareLaunchArgument(
            "use_sonar",
            default_value="true",
            description="Enable the multibeam sonar sensor on the robot model",
        ),
        DeclareLaunchArgument(
            "sonar_rate",
            default_value="",
            description=(
                "Override the multibeam sonar update rate in Hz "
                "(empty keeps the model SDF value)"
            ),
        ),
        DeclareLaunchArgument(
            "use_dvl",
            default_value="true",
            description="Enable the DVL sensor on the robot model",
        ),
        DeclareLaunchArgument(
            "dvl_visualize",
            default_value="false",
            description=(
                "Show DVL beam rays (water mass and bottom mode) in Gazebo GUI"
            ),
        ),
        DeclareLaunchArgument(
            "sonar_spec",
            default_value="default",
            description=(
                "Sonar hardware spec preset: 'default' keeps the model SDF values, "
                "'m750d' matches an Oculus M750d (HF, 30 m, 256 non-equiangular beams)"
            ),
        ),
        DeclareLaunchArgument(
            "sonar_beam_visualize",
            default_value="false",
            description=(
                "Publish Gazebo beam marker lines from the sonar to maxDistance "
                "for GUI visualization"
            ),
        ),
    ]

    return LaunchDescription(args + [OpaqueFunction(function=launch_setup)])
