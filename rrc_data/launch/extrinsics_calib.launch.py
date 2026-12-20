from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, ExecuteProcess
from launch.substitutions import LaunchConfiguration


def generate_launch_description():
    data_path_arg = DeclareLaunchArgument(
        'data_path',
        default_value='/home/ubuntu/rrc_data/src/records/calib',
        description='Directory containing one or more rosbag2 folders to calibrate on',
    )
    dst_path_arg = DeclareLaunchArgument(
        'dst_path',
        default_value='/home/ubuntu/rrc_data/src/records/calib_preprocessed',
        description='Output directory for preprocessed calibration data',
    )

    preprocess_proc = ExecuteProcess(
        cmd=[
            'ros2', 'run', 'direct_visual_lidar_calibration', 'preprocess',
            LaunchConfiguration('data_path'),
            LaunchConfiguration('dst_path'),
            '--points_topic', '/livox/lidar',
            '--image_topic', '/camera/camera/color/image_raw',
            '--camera_info_topic', '/camera/camera/color/camera_info',
            '--intensity_channel', 'auto',
            '-v',
        ],
        output='screen',
        emulate_tty=True,
    )

    return LaunchDescription([
        data_path_arg,
        dst_path_arg,
        preprocess_proc,
    ])