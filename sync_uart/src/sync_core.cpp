#include "stm32_sync/sync_core.hpp"

#include <algorithm>
#include <cerrno>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <ctime>
#include <fcntl.h>
#include <poll.h>
#include <sched.h>
#include <termios.h>
#include <unistd.h>
#include <vector>

namespace stm32_sync {
namespace {

constexpr uint8_t SYNC_MAGIC_0 = 0xAA;
constexpr uint8_t SYNC_MAGIC_1 = 0x55;

constexpr uint8_t CMD_SEED     = 0x01;
constexpr uint8_t CMD_PING     = 0x02;
constexpr uint8_t CMD_SLEW     = 0x03;
constexpr uint8_t CMD_STREAM   = 0x04;

constexpr uint8_t PKT_SEED_ACK = 0x81;
constexpr uint8_t PKT_PONG     = 0x82;
constexpr uint8_t PKT_TRIG     = 0x83;

constexpr int32_t MAX_DELTA_ARR = 960;  // +/- 300 ppm at 3,200,000 ticks/frame
constexpr double  TICKS_PER_PPM = 3.2;  // 3,200,000 * 1e-6

struct __attribute__((packed)) CmdSeed {
    uint64_t utc_sec;
    uint32_t subsec_nsec;
    uint8_t  enable_trig;
    uint8_t  reserved[3];
};

struct __attribute__((packed)) CmdPing {
    uint32_t seq;
};

struct __attribute__((packed)) CmdSlew {
    int32_t delta_arr;
};

struct __attribute__((packed)) PktSeedAck {
    uint64_t utc_sec;
    uint8_t  ok;
};

struct __attribute__((packed)) PktPong {
    uint32_t seq;
    int32_t  delta_arr;
    uint64_t t2_ns;
    uint64_t t3_ns;
};

struct __attribute__((packed)) PktTrig {
    uint64_t utc_sec;
    uint32_t trig_seq;
    uint16_t frame;
    uint16_t reserved;
};

struct Frame {
    uint8_t type = 0;
    uint8_t len  = 0;
    uint8_t payload[64]{};
    int64_t rx_time_ns = 0;
};

struct PingSample {
    int64_t rtt_ns;
    int64_t offset_ns; // stm_time - nuc_time (>0 means STM32 is ahead)
    int32_t reported_delta_arr;
};

int64_t now_realtime_ns() {
    timespec ts{};
    clock_gettime(CLOCK_REALTIME, &ts);
    return static_cast<int64_t>(ts.tv_sec) * 1000000000LL + ts.tv_nsec;
}

int open_serial_raw(const char *dev) {
    int fd = open(dev, O_RDWR | O_NOCTTY | O_NONBLOCK);
    if (fd < 0) {
        std::perror("open serial");
        return -1;
    }

    termios tio{};
    if (tcgetattr(fd, &tio) != 0) {
        std::perror("tcgetattr");
        close(fd);
        return -1;
    }

    cfmakeraw(&tio);
    tio.c_cflag |= (CLOCAL | CREAD);
    tio.c_cflag &= ~CRTSCTS;
    tio.c_cc[VMIN]  = 0;
    tio.c_cc[VTIME] = 0;
    cfsetispeed(&tio, B115200);
    cfsetospeed(&tio, B115200);

    if (tcsetattr(fd, TCSANOW, &tio) != 0) {
        std::perror("tcsetattr");
        close(fd);
        return -1;
    }
    tcflush(fd, TCIOFLUSH);
    return fd;
}

bool send_frame(int fd, uint8_t type, const void *payload, uint8_t len) {
    uint8_t buf[72];
    buf[0] = SYNC_MAGIC_0;
    buf[1] = SYNC_MAGIC_1;
    buf[2] = type;
    buf[3] = len;

    uint8_t chk = type ^ len;
    const auto *p = static_cast<const uint8_t *>(payload);
    for (uint8_t i = 0; i < len; ++i) {
        buf[4 + i] = p[i];
        chk ^= p[i];
    }
    buf[4 + len] = chk;

    const size_t total = 5 + len;
    size_t sent = 0;
    while (sent < total) {
        ssize_t n = write(fd, buf + sent, total - sent);
        if (n > 0) {
            sent += static_cast<size_t>(n);
        } else if (n < 0 && (errno == EAGAIN || errno == EINTR)) {
            pollfd pfd{fd, POLLOUT, 0};
            poll(&pfd, 1, 10);
        } else {
            return false;
        }
    }
    return true;
}

class FrameReader {
public:
    bool read_next(int fd, int timeout_ms, Frame &out, const std::function<bool()> &keep_running) {
        const int64_t deadline = now_realtime_ns() + static_cast<int64_t>(timeout_ms) * 1000000LL;
        while (keep_running()) {
            if (try_parse(out)) {
                return true;
            }
            int64_t rem_ms = (deadline - now_realtime_ns()) / 1000000LL;
            if (rem_ms <= 0) {
                return false;
            }
            pollfd pfd{fd, POLLIN, 0};
            int rc = poll(&pfd, 1, static_cast<int>(rem_ms));
            if (rc > 0 && (pfd.revents & POLLIN)) {
                uint8_t tmp[128];
                ssize_t n = read(fd, tmp, sizeof(tmp));
                int64_t t_rx = now_realtime_ns(); // Capture t4 immediately after read()
                if (n > 0) {
                    last_rx_ns_ = t_rx;
                    rx_buf_.insert(rx_buf_.end(), tmp, tmp + n);
                }
            } else if (rc < 0 && errno != EINTR) {
                return false;
            }
        }
        return false;
    }

private:
    bool try_parse(Frame &out) {
        while (rx_buf_.size() >= 5) {
            if (rx_buf_[0] != SYNC_MAGIC_0 || rx_buf_[1] != SYNC_MAGIC_1) {
                rx_buf_.erase(rx_buf_.begin());
                continue;
            }
            uint8_t type = rx_buf_[2];
            uint8_t len  = rx_buf_[3];
            if (len > sizeof(out.payload)) {
                rx_buf_.erase(rx_buf_.begin());
                continue;
            }
            size_t total = 5 + len;
            if (rx_buf_.size() < total) {
                return false;
            }
            uint8_t chk = type ^ len;
            for (uint8_t i = 0; i < len; ++i) {
                chk ^= rx_buf_[4 + i];
            }
            if (chk != rx_buf_[4 + len]) {
                rx_buf_.erase(rx_buf_.begin());
                continue;
            }
            out.type = type;
            out.len  = len;
            std::memcpy(out.payload, &rx_buf_[4], len);
            out.rx_time_ns = last_rx_ns_;
            rx_buf_.erase(rx_buf_.begin(), rx_buf_.begin() + total);
            return true;
        }
        return false;
    }

    std::vector<uint8_t> rx_buf_;
    int64_t last_rx_ns_ = 0;
};

} // namespace

int run_sync_daemon(const SyncConfig &cfg, const std::function<bool()> &keep_running) {
    if (cfg.rt_priority > 0) {
        sched_param sp{};
        sp.sched_priority = cfg.rt_priority;
        if (sched_setscheduler(0, SCHED_FIFO, &sp) != 0) {
            std::fprintf(stderr, "[warn] SCHED_FIFO unavailable (%s) - running with normal priority\n",
                         std::strerror(errno));
        }
    }

    int fd = open_serial_raw(cfg.device.c_str());
    if (fd < 0) return 1;

    FrameReader reader;

    // 1. One-time UTC seed (+350 us estimate for one-way USB CDC TX delivery)
    int64_t seed_ns = now_realtime_ns() + 350000LL;
    CmdSeed seed{};
    seed.utc_sec     = static_cast<uint64_t>(seed_ns / 1000000000LL);
    seed.subsec_nsec = static_cast<uint32_t>(seed_ns % 1000000000LL);
    seed.enable_trig = cfg.enable_trig ? 1 : 0;

    if (!send_frame(fd, CMD_SEED, &seed, sizeof(seed))) {
        std::fprintf(stderr, "[err] failed to send CMD_SEED\n");
        close(fd);
        return 1;
    }

    bool seeded = false;
    for (int i = 0; i < 10 && !seeded && keep_running(); ++i) {
        Frame f;
        if (reader.read_next(fd, 100, f, keep_running) &&
            f.type == PKT_SEED_ACK && f.len == sizeof(PktSeedAck)) {
            PktSeedAck ack{};
            std::memcpy(&ack, f.payload, sizeof(ack));
            std::printf("[ok] STM32 seeded at UTC %llu (dev=%s, trig_stream=%s)\n",
                        static_cast<unsigned long long>(ack.utc_sec),
                        cfg.device.c_str(),
                        cfg.enable_trig ? "ON" : "OFF");
            std::fflush(stdout);
            seeded = true;
        }
    }
    if (!seeded) {
        std::fprintf(stderr, "[err] timed out waiting for PKT_SEED_ACK\n");
        close(fd);
        return 1;
    }

    // 2. Continuous 10 Hz 4-timestamp pings + 2 s min-RTT window + PI servo
    constexpr int    WINDOW_SIZE = 20;    // 20 pings @ 10 Hz = 2.0 s per servo update
    constexpr double DT_SEC      = 2.0;
    constexpr double KP          = 0.25;  // 250 ppm per ms error
    constexpr double KI          = 0.025; // Damping ratio ~0.79

    double i_ppm = 0.0;
    uint32_t seq = 0;
    uint64_t trig_rx_count = 0;
    std::vector<PingSample> window;
    window.reserve(WINDOW_SIZE);

    std::printf("%-6s %10s %11s %9s %9s %9s\n",
                "WIN", "MIN_RTT_us", "OFFSET_us", "I_ppm", "CMD_dARR", "TRIG_RX");
    std::fflush(stdout);

    int win_idx = 0;
    while (keep_running()) {
        CmdPing ping{++seq};
        int64_t t1 = now_realtime_ns();
        if (!send_frame(fd, CMD_PING, &ping, sizeof(ping))) {
            std::fprintf(stderr, "[err] write failed\n");
            break;
        }

        bool got_pong = false;
        int64_t wait_deadline = t1 + 40000000LL;
        while (keep_running() && !got_pong) {
            int rem_ms = static_cast<int>((wait_deadline - now_realtime_ns()) / 1000000LL);
            if (rem_ms <= 0) break;

            Frame f;
            if (!reader.read_next(fd, rem_ms, f, keep_running)) break;

            if (f.type == PKT_TRIG && f.len == sizeof(PktTrig)) {
                ++trig_rx_count;
            } else if (f.type == PKT_PONG && f.len == sizeof(PktPong)) {
                PktPong pong{};
                std::memcpy(&pong, f.payload, sizeof(pong));
                if (pong.seq == seq && pong.t2_ns > 0 && pong.t3_ns >= pong.t2_ns) {
                    int64_t t2 = static_cast<int64_t>(pong.t2_ns);
                    int64_t t3 = static_cast<int64_t>(pong.t3_ns);
                    int64_t t4 = f.rx_time_ns;

                    int64_t rtt_ns = (t4 - t1) - (t3 - t2);
                    int64_t off_ns = ((t2 - t1) + (t3 - t4)) / 2;

                    if (rtt_ns > 0 && rtt_ns < 10000000LL) {
                        window.push_back({rtt_ns, off_ns, pong.delta_arr});
                    }
                    got_pong = true;
                }
            }
        }

        if (static_cast<int>(window.size()) >= WINDOW_SIZE) {
            auto best = std::min_element(
                window.begin(), window.end(),
                [](const PingSample &a, const PingSample &b) { return a.rtt_ns < b.rtt_ns; });

            double off_sec = static_cast<double>(best->offset_ns) * 1e-9;
            double p_ppm   = KP * off_sec * 1e6;
            double cand_i  = std::clamp(i_ppm + KI * DT_SEC * off_sec * 1e6, -200.0, 200.0);
            double u_ppm   = p_ppm + cand_i;

            if (std::abs(u_ppm) < 300.0 || (u_ppm * off_sec < 0.0)) {
                i_ppm = cand_i;
            }
            u_ppm = std::clamp(p_ppm + i_ppm, -300.0, 300.0);

            int32_t delta_arr = std::clamp(
                static_cast<int32_t>(std::llround(u_ppm * TICKS_PER_PPM)),
                -MAX_DELTA_ARR, MAX_DELTA_ARR);

            CmdSlew slew{delta_arr};
            send_frame(fd, CMD_SLEW, &slew, sizeof(slew));

            std::printf("%-6d %10.1f %11.1f %+9.2f %+9d %9llu\n",
                        ++win_idx,
                        static_cast<double>(best->rtt_ns) * 1e-3,
                        static_cast<double>(best->offset_ns) * 1e-3,
                        i_ppm,
                        delta_arr,
                        static_cast<unsigned long long>(trig_rx_count));
            std::fflush(stdout);
            window.clear();
        }

        int64_t next_ping_ns = t1 + 100000000LL;
        while (keep_running()) {
            int rem_ms = static_cast<int>((next_ping_ns - now_realtime_ns()) / 1000000LL);
            if (rem_ms <= 0) break;
            Frame f;
            if (reader.read_next(fd, rem_ms, f, keep_running) && f.type == PKT_TRIG) {
                ++trig_rx_count;
            }
        }
    }

    close(fd);
    return 0;
}

} // namespace stm32_sync