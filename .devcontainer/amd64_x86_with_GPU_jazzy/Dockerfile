FROM nvidia/cuda:12.6.2-devel-ubuntu24.04

# basic args
ARG ROS_DISTRO=jazzy
ARG USERNAME=container_user
ARG USER_UID=1000
ARG USER_GID=$USER_UID

# Add the following labels
LABEL org.opencontainers.image.description="Data collection"
LABEL org.opencontainers.image.title="RRCData"
LABEL org.opencontainers.image.vendor="Tarun R"
LABEL org.opencontainers.image.source="https://github.com/rtarun1/rrc-data"
LABEL maintainer="tarun.ramak@gmail.com"
LABEL org.opencontainers.image.licenses="MIT"

# handle default shell
SHELL ["/bin/bash", "-c"]
ENV SHELL=/bin/bash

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
    && rm -rf /var/lib/apt/lists/*

# Disable apt-get warnings
RUN apt-get update || true && apt-get install -y --no-install-recommends apt-utils dialog curl && \
  rm -rf /var/lib/apt/lists/*

# Setup ROS Apt sources
RUN curl -L -s -f -o /tmp/ros2-apt-source.deb https://github.com/ros-infrastructure/ros-apt-source/releases/download/1.2.0/ros2-apt-source_1.2.0.noble_all.deb \
    && echo "0804d9b13db770eb87019be414cd78378835228ad5fa801fc88758596dd8f7e5 */tmp/ros2-apt-source.deb" | sha256sum --strict --check \
    && apt-get update \
    && apt-get install /tmp/ros2-apt-source.deb \
    && rm -f /tmp/ros2-apt-source.deb \
    && rm -rf /var/lib/apt/lists/*

# setup environment
ENV LANG=C.UTF-8
ENV LC_ALL=C.UTF-8

# Create non root user with sudo privilege
RUN (userdel -r ubuntu || true) \
    && groupadd --gid $USER_GID $USERNAME \
    && useradd --uid $USER_UID --gid $USER_GID -m $USERNAME \
    && apt-get update \
    && apt-get install -y sudo \
    && echo $USERNAME ALL=\(root\) NOPASSWD:ALL > /etc/sudoers.d/$USERNAME \
    && chmod 0440 /etc/sudoers.d/$USERNAME
USER $USERNAME

ENV ROS_DISTRO=$ROS_DISTRO

# install ros2 packages
RUN sudo apt-get update && sudo apt-get install -y --no-install-recommends \
    ros-$ROS_DISTRO-desktop \
    && sudo rm -rf /var/lib/apt/lists/*

# setup entrypoint
COPY ./ros_entrypoint.sh /

ENTRYPOINT ["/ros_entrypoint.sh"]

# install bootstrap tools
RUN sudo apt-get update && sudo apt-get install --no-install-recommends -y \
    build-essential \
    git \
    bash-completion \
    python3-colcon-common-extensions \
    python3-colcon-mixin \
    python3-rosdep \
    python3-vcstool \
    python3-pip \
    && sudo rm -rf /var/lib/apt/lists/*

# bootstrap rosdep
RUN sudo rosdep init && \
    rosdep update --rosdistro $ROS_DISTRO

# setup colcon mixin and metadata
RUN sudo colcon mixin add default \
    https://raw.githubusercontent.com/colcon/colcon-mixin-repository/master/index.yaml && \
    sudo colcon mixin update && \
    sudo colcon metadata add default \
    https://raw.githubusercontent.com/colcon/colcon-metadata-repository/master/index.yaml && \
    sudo colcon metadata update

# echo sources
RUN echo 'source /usr/share/bash-completion/bash_completion' | sudo tee -a ~/.bashrc > /dev/null && \
    echo 'source /usr/share/colcon_argcomplete/hook/colcon-argcomplete.bash' | sudo tee -a ~/.bashrc > /dev/null && \
    echo "source /opt/ros/${ROS_DISTRO}/setup.bash" | sudo tee -a ~/.bashrc > /dev/null

# Install deps
RUN sudo apt-get update && sudo apt-get install -y --no-install-recommends \
    gnupg \
    software-properties-common \
    libtiff-dev \
    libegl1 \
    libxext6 \
    libvulkan1 \
    freeglut3-dev \
    vulkan-tools \
    libdc1394-dev \
    mesa-utils \
    libssl-dev \
    libusb-1.0-0-dev \
    libudev-dev \
    pkg-config \
    libgtk-3-dev \
    cmake \
    build-essential \
    ssh \
    udev \
    libglfw3-dev \
    libgl1-mesa-dev \
    libglu1-mesa-dev \
    libaprutil1-dev \
    at \
    v4l-utils \
    xterm \
    tmux \
    vim \
    nano \
    tree \
    python3.12-venv \
    wget \
    ffmpeg \
    libsm6 \
    git \
    ninja-build \
    libgoogle-glog-dev \
    libgflags-dev \
    libsuitesparse-dev \
    libomp-dev \
    libboost-all-dev \
    libmetis-dev \
    libfmt-dev \
    libspdlog-dev \
    libglm-dev \
    libpng-dev \
    libjpeg-dev \
    && sudo apt-get autoremove -y \
    && sudo apt-get clean -y \
    && sudo rm -rf /var/lib/apt/lists/*

# Build and install Realsense-SDK
WORKDIR /home/$USERNAME
RUN git clone --depth=1 --progress https://github.com/IntelRealSense/librealsense.git \
    && cd librealsense \
    && mkdir build && cd build \
    && cmake ../ -DFORCE_RSUSB_BACKEND=ON -DCMAKE_BUILD_TYPE=Release \
    && make -j$(nproc) \
    && sudo make install \
    && cd ../.. \
    && sudo rm -rf librealsense

# Build and install Livox-SDK2
WORKDIR /home/$USERNAME
RUN git clone --depth=1 --progress https://github.com/Livox-SDK/Livox-SDK2 \
    && cd Livox-SDK2 \
    && mkdir build && cd build \
    && cmake .. \
    && make -j$(nproc) \
    && sudo make install -j$(nproc) \
    && cd ../.. \
    && sudo rm -rf Livox-SDK2

WORKDIR /home/$USERNAME
RUN git clone https://github.com/ceres-solver/ceres-solver \
    && cd ceres-solver \
    && git checkout e47a42c2957951c9fafcca9995d9927e15557069 \
    && mkdir build \
    && cd build \
    && cmake .. -DBUILD_EXAMPLES=OFF -DBUILD_TESTING=OFF -DBUILD_BENCHMARKS=OFF -DUSE_CUDA=OFF \
    && make -j$(nproc) \
    && sudo make install \
    && cd ../.. \
    && sudo rm -rf ceres-solver

# Build and install small_gicp
WORKDIR /home/$USERNAME
RUN git clone --depth=1 https://github.com/koide3/small_gicp.git \
    && cd small_gicp \
    && mkdir build && cd build \
    && cmake .. -DCMAKE_BUILD_TYPE=Release \
    && make -j$(nproc) \
    && sudo make install \
    && cd ../.. \
    && sudo rm -rf small_gicp

# Build and install GTSAM
WORKDIR /home/$USERNAME
RUN git clone https://github.com/borglab/gtsam \
    && cd gtsam \
    && git checkout 4.3a0 \
    && mkdir build && cd build \
    && cmake .. -DGTSAM_BUILD_EXAMPLES_ALWAYS=OFF \
         -DGTSAM_BUILD_TESTS=OFF \
         -DGTSAM_WITH_TBB=OFF \
         -DGTSAM_USE_SYSTEM_EIGEN=ON \
         -DGTSAM_BUILD_WITH_MARCH_NATIVE=OFF \
    && make -j$(nproc) \
    && sudo make install \
    && cd ../.. \
    && sudo rm -rf gtsam

WORKDIR /home/$USERNAME
RUN git clone https://github.com/koide3/iridescence --recursive \
    && cd iridescence \
    && mkdir build && cd build \
    && cmake .. -DCMAKE_BUILD_TYPE=Release \
    && make -j$(nproc) \
    && sudo make install \
    && cd ../.. \
    && sudo rm -rf iridescence

WORKDIR /home/$USERNAME
RUN git clone https://github.com/koide3/gtsam_points \
    && cd gtsam_points \
    && mkdir build && cd build \
    && cmake .. -DBUILD_WITH_CUDA=ON \
    && make -j$(nproc) \
    && sudo make install \
    && cd ../.. \
    && sudo rm -rf gtsam_points

RUN sudo ldconfig

COPY rosPkgs.list /tmp/rosPkgs.list
RUN sudo apt-get update \
    && sudo apt-get -y install --no-install-recommends $(cat /tmp/rosPkgs.list) \
    && sudo rm -rf /var/lib/apt/lists/*