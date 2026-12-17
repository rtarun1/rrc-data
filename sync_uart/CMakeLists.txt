cmake_minimum_required(VERSION 3.16)
project(stm32_sync LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

# Shared core library
add_library(stm32_sync_core STATIC
    src/sync_core.cpp
)
target_include_directories(stm32_sync_core PUBLIC
    $<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}/include>$<INSTALL_INTERFACE:include>
)
target_compile_options(stm32_sync_core PRIVATE -O2 -Wall -Wextra)

# Standalone executable (always built)
add_executable(stm32_sync_daemon src/main_standalone.cpp)
target_link_libraries(stm32_sync_daemon PRIVATE stm32_sync_core)

# Detect ROS 2 (ament_cmake + rclcpp)
find_package(ament_cmake QUIET)
find_package(rclcpp QUIET)

if(ament_cmake_FOUND AND rclcpp_FOUND)
    message(STATUS "ROS 2 detected: building stm32_sync_node and stm32_sync_daemon")

    add_executable(stm32_sync_node src/main_ros2.cpp)
    target_link_libraries(stm32_sync_node PRIVATE
        stm32_sync_core
        rclcpp::rclcpp
    )

    install(TARGETS
        stm32_sync_daemon
        stm32_sync_node
        DESTINATION lib/${PROJECT_NAME}
    )

    install(DIRECTORY launch
        DESTINATION share/${PROJECT_NAME}
    )

    ament_package()
else()
    message(STATUS "ROS 2 not found: building standalone stm32_sync_daemon only")
    install(TARGETS stm32_sync_daemon RUNTIME DESTINATION bin)
endif()