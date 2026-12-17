from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue


def generate_launch_description():
    device_arg = DeclareLaunchArgument(
        'device',
        default_value='/dev/stm32_sync',
        description='Path to the STM32 USB-CDC serial device',
    )
    enable_trig_arg = DeclareLaunchArgument(
        'enable_trig',
        default_value='false',
        description='Enable PKT_TRIG streaming from the STM32',
    )
    rt_priority_arg = DeclareLaunchArgument(
        'rt_priority',
        default_value='50',
        description='SCHED_FIFO real-time priority (0 disables RT scheduling)',
    )

    stm32_sync_node = Node(
        package='stm32_sync',
        executable='stm32_sync_node',
        name='stm32_sync',
        output='screen',
        parameters=[{
            'device': LaunchConfiguration('device'),
            'enable_trig': ParameterValue(
                LaunchConfiguration('enable_trig'), value_type=bool
            ),
            'rt_priority': ParameterValue(
                LaunchConfiguration('rt_priority'), value_type=int
            ),
        }],
    )

    return LaunchDescription([
        device_arg,
        enable_trig_arg,
        rt_priority_arg,
        stm32_sync_node,
    ])