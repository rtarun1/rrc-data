#!/bin/bash

alias wss="source /home/ubuntu/rrc_data/install/setup.bash && echo \"Sourced RRC Data workspace.\""
alias wsb="cd /home/ubuntu/rrc_data && colcon build --symlink-install --cmake-args -DCMAKE_EXPORT_COMPILE_COMMANDS=ON && wss"
alias wsd="rm -rf /home/ubuntu/rrc_data/build /home/ubuntu/rrc_data/install /home/ubuntu/rrc_data/log && echo \"Deleted build, install, and log directories.\""