# stm32_sync

Low-jitter USB-CDC 4-timestamp clock synchronization daemon for STM32 hardware trigger controllers. Builds both a standalone C++ executable (`stm32_sync_daemon`) and a ROS 2 node (`stm32_sync_node`) from a single `CMakeLists.txt`.

## 1. Install udev Rule (Host Machine)

Creates `/dev/stm32_sync` with `0666` permissions for any STM32 Virtual COM Port (`0483:5740`):

```bash
sudo cp udev/99-stm32-sync.rules /etc/udev/rules.d/
sudo udevadm control --reload-rules
sudo udevadm trigger
ls -l /dev/stm32_sync
```

## 2. Build

### Option A: With ROS 2 (`colcon`)

```bash
cd ~/rrc_data
colcon build --packages-select stm32_sync --symlink-install
source install/setup.bash

```

### Option B: Standalone (No ROS 2)

```bash
cd stm32_sync
mkdir -p build && cd build
cmake ..
make -j$(nproc)
```

## 3. Run

### Standalone CLI

```bash
./stm32_sync_daemon [/dev/stm32_sync] [--trig]
```

### ROS 2 Node

```bash
ros2 run stm32_sync stm32_sync_node --ros-args -p device:=/dev/stm32_sync -p enable_trig:=false
```

### In a ROS 2 Launch File

```python
stm32_sync_node = Node(
    package='stm32_sync',
    executable='stm32_sync_node',
    name='stm32_sync',
    output='screen',
    parameters=[{
        'device': '/dev/stm32_sync',
        'enable_trig': False,
        'rt_priority': 50,
    }],
)
```

## Notes

* **Real-time priority (`SCHED_FIFO`):** Works without `sudo` when `RLIMIT_RTPRIO >= 50` (e.g., `--ulimit=rtprio=99` in Docker) or with `sudo setcap cap_sys_nice+ep ./stm32_sync_daemon`.
* **Serial permissions:** No `sudo` needed once `99-stm32-sync.rules` (`MODE="0666"`) is installed on the host.
