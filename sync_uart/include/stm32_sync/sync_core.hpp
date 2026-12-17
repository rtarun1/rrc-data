#pragma once

#include <cstdint>
#include <functional>
#include <string>

namespace stm32_sync {

struct SyncConfig {
    std::string device = "/dev/stm32_sync";
    bool enable_trig   = false;
    int rt_priority    = 50; // 0 disables SCHED_FIFO request
};

// Runs the seed + 10 Hz 4-timestamp PI servo loop until keep_running() returns false.
// Returns 0 on clean shutdown, non-zero on fatal error.
int run_sync_daemon(const SyncConfig &cfg, const std::function<bool()> &keep_running);

} // namespace stm32_sync