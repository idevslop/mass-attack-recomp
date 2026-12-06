// KMA Recomp Achievements: RecompLauncher's own events for the in-game
// Checklist. The SDK (third_party/rl_achievements) is a no-op when the runner
// is started without RL_SESSION, so this is safe in every build.
//
// The checklist state lives in the decoded save buffer in ARM9 main RAM. The
// five pages of seven tasks are 35 bytes at kChecklistBase. Before a file is
// loaded the buffer is erased (0xFF); that is not a valid baseline. Once the
// game has decoded a save the bytes are 0/1: take that snapshot as the
// baseline so loading a 100% save unlocks nothing, then fire later 0 -> 1
// transitions.
#include "kma_achievements.h"

#include "rl_achievements.h"
#include "state.h"

#include <cstdint>
#include <cstdio>

namespace {

constexpr uint32_t kChecklistBase = 0x022FB919u;
constexpr int kChecklistCount = 35;
constexpr uint64_t kAllTasks = (1ull << kChecklistCount) - 1ull;
constexpr int kStableFrames = 15;

uint64_t g_last;
uint64_t g_candidate;
int g_stable;
bool g_started;
bool g_baselined;

bool read_checklist(uint64_t& flags) {
    flags = 0;
    for (int index = 0; index < kChecklistCount; ++index) {
        const uint8_t value = bus_debug_read8(
            9, kChecklistBase + static_cast<uint32_t>(index));
        // Erased flash is 0xFF; a decoded save only uses 0/1 here.
        if (value == 0xFF) return false;
        if (value != 0) flags |= 1ull << index;
    }
    return true;
}

void fire(int index) {
    char name[32];
    std::snprintf(name, sizeof name, "checklist_%02d", index + 1);
    std::fprintf(stderr, "[achievements] event %s\n", name);
    rl_ach_event(name);
}

}  // namespace

extern "C" void kma_achievements_init(void) {
    if (g_started) return;
    g_started = true;
    rl_ach_set_info("mass-attack-recomp", "0.0.19");
    const int connected = rl_ach_init("", nullptr, nullptr);
    std::fprintf(stderr, "[achievements] %s\n",
                 connected ? "connected to RecompLauncher"
                           : "no RecompLauncher (events are only logged)");
}

extern "C" void kma_achievements_frame(void) {
    if (!g_started) kma_achievements_init();
    rl_ach_frame();

    uint64_t now = 0;
    if (!read_checklist(now)) return;

    if (!g_baselined) {
        g_last = now;
        g_candidate = now;
        g_stable = 0;
        g_baselined = true;
        rl_ach_save_loaded();
        std::fprintf(stderr, "[achievements] baseline %08llx\n",
                     static_cast<unsigned long long>(g_last));
        return;
    }

    // The Checklist screen briefly initialises its 35-byte display copy to
    // all ones before writing the real save flags. Require a state to hold
    // for several frames, and treat a 0 -> all-ones jump as a re-baseline
    // (save load / display init), not as 35 simultaneous unlocks.
    if (now != g_candidate) {
        g_candidate = now;
        g_stable = 0;
        return;
    }
    if (g_stable < kStableFrames) {
        ++g_stable;
        if (g_stable < kStableFrames) return;
    }
    if (g_candidate == kAllTasks && g_last == 0) {
        g_last = g_candidate;
        return;
    }

    const uint64_t changed = g_candidate & ~g_last;
    for (int index = 0; index < kChecklistCount; ++index) {
        if (changed & (1ull << index)) fire(index);
    }
    g_last = g_candidate;
}
