import os
import datetime
from launch import LaunchDescription
from launch.actions import (
    IncludeLaunchDescription,
    DeclareLaunchArgument,
    TimerAction,
)
from ament_index_python.packages import get_package_share_directory
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import (
    PathJoinSubstitution,
    LaunchConfiguration,
)
from launch.conditions import IfCondition
from launch_ros.actions import Node
from launch_ros.substitutions import FindPackageShare


def generate_launch_description():
    launch_arguments = [
        DeclareLaunchArgument(
            'record',
            default_value='True',
            description='Record in rosbag'
        )
    ]

    record = LaunchConfiguration("record")

    get_current_timestamp = datetime.datetime.now().strftime('%Y-%m-%d_%H-%M-%S')
    log_full_path = os.path.join('/home/ubuntu/rrc_data/src/records/', get_current_timestamp)
    rosbag_full_path = os.path.join(log_full_path, 'rosbag')

    package_path = get_package_share_directory('rrc_data')

    stm32_sync_launch = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            PathJoinSubstitution([
                FindPackageShare('stm32_sync'),
                'launch',
                'stm32_sync.launch.py',
            ])
        ),
        launch_arguments={
            'device': '/dev/stm32_sync',
            'enable_trig': 'false',
        }.items(),
    )

    camera1_launch = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            PathJoinSubstitution(
                [FindPackageShare("realsense2_camera"), "launch", "rs_launch.py"]
            ),
        ),
        launch_arguments={
            'enable_color': 'true',
            'rgb_camera.color_profile': '640x480x60',
            'rgb_camera.color_format': 'RGB8',
            'rgb_camera.enable_auto_exposure': 'true',
            'enable_depth': 'true',
            'depth_module.depth_profile': '640x480x60',
            'depth_module.enable_auto_exposure': 'true',
            'align_depth.enable': 'true',
            'enable_infra': 'false',
            'enable_sync': 'true',
            'depth_module.inter_cam_sync_mode': '4',
            'gyro_fps' : '200',
            'accel_fps' : '100',
            'enable_gyro' : 'true',
            'enable_accel' : 'true',
            'unite_imu_method' : "1",
        }.items(),
    )

    blackfly_launch = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            PathJoinSubstitution(
                [FindPackageShare("rrc_data"), "launch", "blackfly.launch.py"]
            ),
        ),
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
                'config_path': '/home/ubuntu/rrc_data/src/third_party/glim/config_cpu'
            }
        ],
        output='screen',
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
        period=15.0,
        actions=[rosbag_recorder_launch],
        condition=IfCondition(record),
    )

    sensors_with_delay = TimerAction(
        period=5.0,
        actions=[
            livox_launch,
            camera1_launch
        ],
    )

    nodes = [
        stm32_sync_launch,
        # blackfly_launch,
        sensors_with_delay,
        # camera1_launch,
        # rviz_node,
        # glim_node,
        rosbag_with_delay,
    ]

    return LaunchDescription(launch_arguments + nodes)