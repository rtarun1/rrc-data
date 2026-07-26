import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch_ros.actions import Node

def generate_launch_description():
    
    ground_truth3d_share = get_package_share_directory('ground_truth3d')

    config = os.path.join(
        get_package_share_directory('ground_truth3d'),
        'config',
        'sync_saver.yaml'
    )

    rosbag_play_launch = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(ground_truth3d_share, 'launch', 'rosbag_play.launch.py')
        ),
        launch_arguments={
            # 'serial_no': "'213522251148'",
            'bag_dir': "/home/container_user/ground_truth3d/src/records/2026-04-18_02-42-52/rosbag"
        }.items(),
    )

    synced_saver_node = Node(
        package='ground_truth3d',
        executable='synced_saver',
        name='synced_saver',
        parameters=[config],
        output='screen'
    )

    return LaunchDescription([
        synced_saver_node,
        rosbag_play_launch
    ])