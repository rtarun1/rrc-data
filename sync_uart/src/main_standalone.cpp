#include "stm32_sync/sync_core.hpp"

#include <csignal>
#include <cstring>

namespace {
volatile sig_atomic_t g_running = 1;
void handle_sig(int) { g_running = 0; }
} // namespace

int main(int argc, char **argv) {
    std::signal(SIGINT, handle_sig);
    std::signal(SIGTERM, handle_sig);

    stm32_sync::SyncConfig cfg;
    if (argc >= 2) {
        cfg.device = argv[1];
    }
    if (argc >= 3 && std::strcmp(argv[2], "--trig") == 0) {
        cfg.enable_trig = true;
    }

    return stm32_sync::run_sync_daemon(cfg, [] { return g_running != 0; });
}