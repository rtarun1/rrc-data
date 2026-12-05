from glob import glob
from setuptools import setup
import os

package_name = 'rs_sync'
data_files = [
    ('share/ament_index/resource_index/packages', ['resource/' + package_name]),
    ('share/' + package_name, ['package.xml', 'README.md', 'Makefile', '.gitignore', 'LICENSE']),
    (os.path.join('share', package_name, 'config'), glob('config/*')),
    (os.path.join('share', package_name, 'launch'), glob('launch/*.launch.py')),
    (os.path.join('share', package_name, 'scripts'), glob('scripts/*.sh')),
    (os.path.join('share', package_name, 'systemd'), glob('systemd/*.service')),
    (os.path.join('share', package_name, 'kernel'), glob('kernel/*.c') + glob('kernel/*.dts') + glob('kernel/Makefile')),
    (os.path.join('share', package_name, 'clock_diagnostics'), glob('clock_diagnostics/*.py') + glob('clock_diagnostics/*.sh') + glob('clock_diagnostics/README.md')),
]
setup(
    name=package_name,
    version='0.1.0',
    packages=[],
    data_files=data_files,
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='rs_sync maintainers',
    maintainer_email='maintainers@example.invalid',
    description='Raspberry Pi PTP/PHC synchronization and GPIO pulse support',
    license='GPL-2.0-only',
)
