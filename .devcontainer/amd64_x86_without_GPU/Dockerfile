FROM ubuntu:24.04

# basic args
ARG ROS_DISTRO=jazzy
ARG USERNAME=ubuntu
ARG USER_UID=1000
ARG USER_GID=$USER_UID

# Add the following labels
LABEL org.opencontainers.image.description="Data collection"
LABEL org.opencontainers.image.title="RRCData"
LABEL org.opencontainers.image.vendor="Tarun R"
LABEL org.opencontainers.image.source="https://github.com/rtarun1/rrc-data"
LABEL maintainer="tarun.ramak@gmail.com"
LABEL org.opencontainers.image.licenses="MIT"

USER root

# handle default shell
SHELL ["/bin/bash", "-c"]
ENV SHELL=/bin/bash

# set ROS distro env
ENV ROS_DISTRO=$ROS_DISTRO

# setup locales
ENV LANG=C.UTF-8
ENV LC_ALL=C.UTF-8

# setup timezone
RUN echo 'Asia/Kolkata' > /etc/timezone && \
    ln -s /usr/share/zoneinfo/Asia/Kolkata /etc/localtime && \
    apt-get update && \
    apt-get install -q -y --no-install-recommends tzdata && \
    rm -rf /var/lib/apt/lists/*

# install packages
RUN apt-get update && apt-get install -q -y --no-install-recommends \
    dirmngr \
    gnupg2 \
    curl \
    ca-certificates \
    software-properties-common \
    tzdata \
    && rm -rf /var/lib/apt/lists/*

# Setup ROS Apt sources
RUN add-apt-repository universe \
    && export ROS_APT_SOURCE_VERSION=$(curl -s https://api.github.com/repos/ros-infrastructure/ros-apt-source/releases/latest | grep -F "tag_name" | awk -F'"' '{print $4}') \
    && curl -L -o /tmp/ros2-apt-source.deb "https://github.com/ros-infrastructure/ros-apt-source/releases/download/${ROS_APT_SOURCE_VERSION}/ros2-apt-source_${ROS_APT_SOURCE_VERSION}.$(. /etc/os-release && echo ${UBUNTU_CODENAME:-${VERSION_CODENAME}})_all.deb" \
    && dpkg -i /tmp/ros2-apt-source.deb

RUN curl -s --compressed "https://koide3.github.io/ppa/ubuntu2404/KEY.gpg" | gpg --dearmor | tee /etc/apt/trusted.gpg.d/koide3_ppa.gpg >/dev/null \
    && echo "deb [signed-by=/etc/apt/trusted.gpg.d/koide3_ppa.gpg] https://koide3.github.io/ppa/ubuntu2404 ./" | tee /etc/apt/sources.list.d/koide3_ppa.list

# install packages
RUN apt-get update && apt-get install -q -y --no-install-recommends \
    bash-completion \
    python3-colcon-common-extensions \
    python3-colcon-mixin \
    python3-rosdep \
    python3-argcomplete \
    python3-vcstool \
    python3-pip \
    libssl-dev \
    libusb-1.0-0-dev \
    libudev-dev \
    pkg-config \
    libgtk-3-dev \
    wget \
    cmake \
    build-essential \
    libglfw3-dev \
    libgl1-mesa-dev \
    libglu1-mesa-dev \
    at \
    v4l-utils \
    xterm \
    tmux \
    vim \
    nano \
    tree \
    git \
    libiridescence-dev libboost-all-dev libglfw3-dev libmetis-dev libgtsam-points-dev \
    && rm -rf /var/lib/apt/lists/*

# install ros2 packages
RUN apt-get update && apt-get install -y --no-install-recommends \
    ros-$ROS_DISTRO-desktop \
    && rm -rf /var/lib/apt/lists/*

# setup entrypoint
COPY ./ros_entrypoint.sh /

ENTRYPOINT ["/ros_entrypoint.sh"]

# bootstrap rosdep
RUN rosdep init && \
    rosdep update --rosdistro $ROS_DISTRO

# install ros2 packages
COPY ./rosPkgs.list /tmp/rosPkgs.list
RUN apt-get update && apt-get install -y --no-install-recommends \
    $(cat /tmp/rosPkgs.list) \
    && rm -rf /var/lib/apt/lists/*

# setup colcon mixin and metadata
RUN colcon mixin add default \
    https://raw.githubusercontent.com/colcon/colcon-mixin-repository/master/index.yaml && \
 colcon mixin update && \
 colcon metadata add default \
    https://raw.githubusercontent.com/colcon/colcon-metadata-repository/master/index.yaml && \
 colcon metadata update

 
# echo sources
RUN echo 'source /usr/share/bash-completion/bash_completion' >> /home/$USERNAME/.bashrc && \
    echo 'source /usr/share/colcon_argcomplete/hook/colcon-argcomplete.bash' >> /home/$USERNAME/.bashrc && \
    echo "source /opt/ros/${ROS_DISTRO}/setup.bash" >> /home/$USERNAME/.bashrc && \
    echo 'eval "$(register-python-argcomplete3 ros2)"' >> /home/$USERNAME/.bashrc && \
    echo 'eval "$(register-python-argcomplete3 colcon)"' >> /home/$USERNAME/.bashrc

# Build and install Realsense-SDK
WORKDIR /home/$USERNAME
RUN git clone --depth=1 --progress https://github.com/IntelRealSense/librealsense.git --branch v2.56.2 \
    && cd librealsense \
    && mkdir build && cd build \
    && cmake ../ -DFORCE_RSUSB_BACKEND=ON -DCMAKE_BUILD_TYPE=Release \
    && make -j$(nproc) \
    && make install \
    && cd ../.. \
    && rm -rf librealsense

# Build and install Livox-SDK2
WORKDIR /home/$USERNAME
RUN git clone --depth=1 --progress https://github.com/Livox-SDK/Livox-SDK2 \
    && cd Livox-SDK2 \
    && mkdir build && cd build \
    && cmake .. \
    && make -j$(nproc) \
    && make install -j$(nproc) \
    && cd ../.. \
    && rm -rf Livox-SDK2

# Build and install small_gicp
WORKDIR /home/$USERNAME
RUN git clone --depth=1 https://github.com/koide3/small_gicp.git \
    && cd small_gicp \
    && mkdir build && cd build \
    && cmake .. -DCMAKE_BUILD_TYPE=Release \
    && make -j$(nproc) \
    && make install \
    && cd ../.. \
    && rm -rf small_gicp


RUN echo 'export TERM="xterm-256color"' | tee -a /home/$USERNAME/.bashrc > /dev/null && \
echo "export PS1='\\[\\033[01;32m\\]\\u@\\h:\\[\\033[01;34m\\]\\w\\$\\[\\033[00m\\] '" | tee -a /home/$USERNAME/.bashrc > /dev/null

# give bro sudo
RUN echo "${USERNAME} ALL=(ALL) NOPASSWD:ALL" > /etc/sudoers.d/${USERNAME} \
    && chmod 0440 /etc/sudoers.d/${USERNAME}

USER $USERNAME

# handle default shell
SHELL ["/bin/bash", "-c"]