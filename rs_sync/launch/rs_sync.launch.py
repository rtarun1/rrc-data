"""Control the host-created rs_pulse sysfs device from a ROS 2 container.

PTP/systemd services and kernel-module/Device Tree setup are host responsibilities;
this launch file only starts/stops the GPIO pulse train through the shared sysfs API.
"""
import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, ExecuteProcess, OpaqueFunction, RegisterEventHandler
from launch.event_handlers import OnShutdown
from launch.substitutions import LaunchConfiguration


def _truthy(value: str) -> bool:
    return value.strip().lower() in {"true", "1", "yes", "on"}


def _setup(context, *args, **kwargs):
    enabled = _truthy(LaunchConfiguration("enable_gpio_pulses").perform(context))
    if not enabled:
        return []

    script = os.path.join(get_package_share_directory("rs_sync"), "scripts", "rs-pulse-start.sh")
    stop_script = os.path.join(get_package_share_directory("rs_sync"), "scripts", "rs-pulse-stop.sh")
    start = ExecuteProcess(cmd=["sudo", "-n", "bash", script], output="screen")
    stop = ExecuteProcess(cmd=["sudo", "-n", "bash", stop_script], output="screen")
    return [RegisterEventHandler(OnShutdown(on_shutdown=lambda _event, _context: [stop])), start]


def generate_launch_description():
    return LaunchDescription([
        DeclareLaunchArgument(
            "enable_gpio_pulses",
            default_value="true",
            description="Start/stop the GPIO pulse train through the existing host sysfs device",
        ),
        OpaqueFunction(function=_setup),
    ])