#include "stm32_sync/sync_core.hpp"

#include <atomic>
#include <memory>
#include <thread>
#include <rclcpp/rclcpp.hpp>

int main(int argc, char **argv) {
    rclcpp::init(argc, argv);
    auto node = std::make_shared<rclcpp::Node>("stm32_sync_node");

    stm32_sync::SyncConfig cfg;
    cfg.device      = node->declare_parameter<std::string>("device", "/dev/stm32_sync");
    cfg.enable_trig = node->declare_parameter<bool>("enable_trig", false);
    cfg.rt_priority = node->declare_parameter<int>("rt_priority", 50);

    RCLCPP_INFO(node->get_logger(), "Starting STM32 sync on %s (enable_trig=%s, rt_priority=%d)",
                cfg.device.c_str(), cfg.enable_trig ? "true" : "false", cfg.rt_priority);

    std::atomic<bool> running{true};
    int exit_code = 0;

    std::thread worker([&] {
        exit_code = stm32_sync::run_sync_daemon(cfg, [&] {
            return running.load() && rclcpp::ok();
        });
        if (rclcpp::ok()) {
            rclcpp::shutdown();
        }
    });

    rclcpp::spin(node);
    running.store(false);
    if (worker.joinable()) {
        worker.join();
    }

    if (rclcpp::ok()) {
        rclcpp::shutdown();
    }
    return exit_code;
}