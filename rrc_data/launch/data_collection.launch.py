import os
import datetime
from launch import LaunchDescription
from launch.actions import (
    IncludeLaunchDescription,
    RegisterEventHandler,
    Shutdown,
    DeclareLaunchArgument,
)
from launch.actions import TimerAction
from ament_index_python.packages import get_package_share_directory
from launch.event_handlers import OnProcessExit, OnProcessStart
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import (
    Command,
    FindExecutable,
    PathJoinSubstitution,
    LaunchConfiguration,
    NotSubstitution,
)
from launch.conditions import IfCondition, UnlessCondition
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue
from launch_ros.substitutions import FindPackageShare
from launch_xml.launch_description_sources import XMLLaunchDescriptionSource


def generate_launch_description():
    launch_arguments = []

    launch_arguments.append(
        DeclareLaunchArgument(
            'record',
            default_value='True',
            description='Record in rosbag'
        )
    )

    record = LaunchConfiguration("record")


    get_current_timestamp = datetime.datetime.now().strftime('%Y-%m-%d_%H-%M-%S')
    log_full_path = os.path.join('/home/ubuntu/rrc_data/src/records/', get_current_timestamp)
    rosbag_full_path = os.path.join(log_full_path, 'rosbag')

    package_path = get_package_share_directory('rrc_data')

    camera1_launch = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            PathJoinSubstitution(
                [FindPackageShare("realsense2_camera"), "launch", "rs_launch.py"]
            ),
        ),
        launch_arguments={
            'enable_color': 'true',
            'rgb_camera.color_profile': '848x480x30',  # or '1280x720x30'
            'rgb_camera.color_format': 'RGB8',
            'enable_depth': 'false',                    # set 'false' if you only need RGB + LiDAR
            'depth_module.depth_profile': '848x480x30',
            'align_depth.enable': 'false',             # set 'true' if you need depth aligned to color
            'enable_infra': 'false',
            'enable_sync': 'true',
            'depth_module.inter_cam_sync_mode': '3',
        }.items(),
    )

    livox_launch = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            PathJoinSubstitution(
                [FindPackageShare("livox_ros_driver2"), "launch", "msg_MID360s_launch.py"]
            ),
        ),
    )

    glim_node = Node(
            package='glim_ros',
            executable='glim_rosnode',
            name='glim_rosnode',
            parameters=[
            {
                'config_path': '/home/container_user/rrc_data/src/third_party/glim/config_cpu'
            }
        ],
            output='screen'
        )

    rosbag_recorder_launch = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            [package_path, '/launch/rosbag_recorder.launch.py']
        ),
        launch_arguments={
            'rosbag_storage_dir': rosbag_full_path,
        }.items(),
        condition=IfCondition(record),
    )

    rviz_node = Node(
        package='rviz2',
        executable='rviz2',
        name='rviz2',
        output='log',
        arguments=['-d', get_package_share_directory('rrc_data') + '/rviz/data_collection.rviz'],
    )

    rosbag_with_delay = TimerAction(
        period=5.0,
        actions=[rosbag_recorder_launch],
        condition=IfCondition(record),
    )

    nodes = [
        camera1_launch,
        livox_launch,
        # rviz_node,
        # glim_node,
        rosbag_with_delay,
    ]

    return LaunchDescription(launch_arguments + nodes)