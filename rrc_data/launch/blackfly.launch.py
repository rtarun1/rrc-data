from launch import LaunchDescription
from launch.actions import ExecuteProcess, TimerAction
from launch.substitutions import PathJoinSubstitution
from launch_ros.actions import Node
from launch_ros.substitutions import FindPackageShare


def generate_launch_description():
    blackfly_node = Node(
        package='spinnaker_camera_driver',
        executable='camera_driver_node',
        name='blackfly',
        output='screen',
        parameters=[
            {
                # Select your camera
                'serial_number': '18260532',

                # Image format and acquisition
                'image_width': 1280,
                'image_height': 720,
                'offset_x': 584,
                'offset_y': 664,
                'pixel_format': 'BayerRG8',
                'frame_rate_enable': False,
                'trigger_mode': 'On',
                'trigger_selector': 'FrameStart',
                'trigger_source': 'Action0',
                'trigger_overlap': 'ReadOut',

                # Use the camera's PTP-synchronized timestamps
                'gev_ieee_1588': True,
                'gev_ieee_1588_mode': 'SlaveOnly',
                'use_ieee_1588': True,

                # Include the camera timestamp in each frame
                'chunk_mode_active': True,
                'chunk_selector_timestamp': 'Timestamp',
                'chunk_enable_timestamp': True,

                # Diagnostics and buffering
                'adjust_timestamp': False,
                'buffer_queue_size': 10,
                'diagnostic_min_freq': 27.0,
                'diagnostic_max_freq': 33.0,

                # Action command keys
                'action_group_key': 0x00000001,
                'action_group_mask': 20,
            },
            {
                'parameter_file': PathJoinSubstitution([
                    FindPackageShare('rrc_data'),
                    'config',
                    'blackfly_s.yaml',
                ]),
            },
        ],
    )

    # One-shot latch after the camera finishes initializing
    latch_ptp = TimerAction(
        period=4.0,
        actions=[
            ExecuteProcess(
                cmd=[
                    'ros2', 'param', 'set', '/blackfly',
                    'gev_ieee_1588_data_set_latch', 'true',
                ],
                output='screen',
            )
        ],
    )

    return LaunchDescription([
        blackfly_node,
        latch_ptp,
    ])