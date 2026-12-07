// KMA Recomp Achievements: RecompLauncher's own events for the in-game
// Checklist. The SDK (third_party/rl_achievements) is a no-op when the runner
// is started without RL_SESSION, so this is safe in every build.
//
// The checklist state lives in the decoded save buffer in ARM9 main RAM. The
// five Checklist pages are stored as five 9-byte groups: seven task flags
// followed by two status bytes. The seven flags in each group are in the
// reverse of the Checklist display order (the display uses 10-Kirby Master
// first; the save uses Jumbo Newbie first). Before a file is loaded the buffer
// is erased (0xFF); that is not a valid baseline. Once the game has decoded a
// save the flag bytes are 0/1: take that snapshot as the baseline so loading a
// completed save unlocks nothing, then fire later 0 -> 1 transitions.
//
// Save switches and save states must never look like live unlocks:
//   * any erased/mid-decode snapshot drops the baseline, so the next decoded
//     save is baselined instead of compared with the previous file;
//   * a backup-chip data read marks a save-file load, so the next changed
//     snapshot is baselined instead of fired;
//   * a transition that clears bits is a whole-file replacement, not play;
//   * a runner save state is reported to the SDK as casual and rebaselined.
// Small additive transitions fire every added bit, so several tasks completed
// at once (for example on a stage results screen) all unlock. A large additive
// jump is the display copy or a missed load, and is re-baselined.
#include "kma_achievements.h"

#include "cart_backup.h"
#include "rl_achievements.h"
#include "state.h"

#include <atomic>
#include <cstdint>
#include <cstdio>

namespace {

constexpr uint32_t kChecklistBase = 0x022FB919u;
constexpr int kChecklistCount = 35;
constexpr int kLists = 5;
constexpr int kTasksPerList = 7;
constexpr int kListStride = 9;  // seven task flags + two status bytes
constexpr uint64_t kAllTasks = (1ull << kChecklistCount) - 1ull;
constexpr int kStableFrames = 15;

// Save order within each page is the reverse of the Checklist display order.
// Index i is the save flag, value is the achievement/task number (1-based).
constexpr uint8_t kTaskNumber[kChecklistCount] = {
    7, 6, 5, 4, 3, 2, 1,
    14, 13, 12, 11, 10, 9, 8,
    21, 20, 19, 18, 17, 16, 15,
    28, 27, 26, 25, 24, 23, 22,
    35, 34, 33, 32, 31, 30, 29,
};

uint64_t g_last;
uint64_t g_candidate;
uint64_t g_last_read_serial;
int g_stable;
bool g_started;
bool g_baselined;
bool g_save_read_pending;
std::atomic<bool> g_state_loaded{false};

bool read_checklist(uint64_t& flags) {
    uint64_t value = 0;
    for (int list = 0; list < kLists; ++list) {
        for (int task = 0; task < kTasksPerList; ++task) {
            const uint8_t byte = bus_debug_read8(
                9, kChecklistBase +
                       static_cast<uint32_t>(list * kListStride + task));
            // Erased flash is 0xFF; a decoded save only uses 0/1 here.
            // Anything else means the game is between decode and display and
            // the snapshot cannot be compared with the previous one.
            if (byte > 1) return false;
            if (byte != 0) {
                value |= 1ull << (list * kTasksPerList + task);
            }
        }
    }
    flags = value;
    return true;
}

void fire(int save_index) {
    const int task = kTaskNumber[save_index];
    char name[32];
    std::snprintf(name, sizeof name, "checklist_%02d", task);
    std::fprintf(stderr, "[achievements] event %s (save bit %d)\n", name,
                 save_index);
    rl_ach_event(name);
}

int popcount64(uint64_t value) {
    int count = 0;
    while (value) {
        value &= value - 1;
        ++count;
    }
    return count;
}

void rebaseline(uint64_t flags, const char* reason) {
    g_last = flags;
    g_candidate = flags;
    g_stable = 0;
    g_baselined = true;
    rl_ach_save_loaded();
    std::fprintf(stderr, "[achievements] baseline %08llx (%s)\n",
                 static_cast<unsigned long long>(flags), reason);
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

extern "C" void kma_achievements_state_loaded(void) {
    g_state_loaded.store(true, std::memory_order_relaxed);
}

extern "C" void kma_achievements_frame(void) {
    if (!g_started) kma_achievements_init();
    rl_ach_frame();

    if (g_state_loaded.exchange(false, std::memory_order_relaxed)) {
        // A save state is not live play. Tell the SDK so later unlocks cannot
        // count as Ranked, then rebaseline from the restored RAM.
        rl_ach_casual("save_state");
        rl_ach_save_loaded();
        g_baselined = false;
        g_stable = 0;
        g_save_read_pending = false;
        std::fprintf(stderr, "[achievements] save state loaded; rebaseline\n");
        return;
    }

    // A backup-chip data read means the game is loading a save file. The
    // checklist bytes for that file land a few frames later, so the next
    // changed snapshot must become a baseline instead of a batch of unlocks.
    const uint64_t read_serial = nds_cart_backup_read_serial();
    if (read_serial != g_last_read_serial) {
        g_last_read_serial = read_serial;
        g_save_read_pending = true;
    }

    uint64_t now = 0;
    if (!read_checklist(now)) {
        // Erased flash or a mid-decode/display rewrite. Forget the old
        // snapshot so the next decoded save is baselined instead of diffed
        // against the previous file (which could unlock a single task on a
        // save switch from a fresh file to a just-started one).
        if (g_baselined) {
            std::fprintf(stderr,
                         "[achievements] checklist unavailable; rebaseline pending\n");
        }
        g_baselined = false;
        g_stable = 0;
        return;
    }

    if (!g_baselined) {
        g_save_read_pending = false;
        rebaseline(now, "decoded save");
        return;
    }

    // The Checklist screen briefly initialises its 35-byte display copy to
    // all ones before writing the real save flags. Require a state to hold
    // for several frames so that transient copy never looks like live play.
    if (now != g_candidate) {
        g_candidate = now;
        g_stable = 0;
        return;
    }
    if (g_stable < kStableFrames) {
        ++g_stable;
        if (g_stable < kStableFrames) return;
    }

    if (g_save_read_pending) {
        // The file read has settled. If the flags changed it is the newly
        // loaded file: baseline it. If they did not, it was a read that did
        // not switch files, so keep watching.
        g_save_read_pending = false;
        if (now != g_last) {
            rebaseline(now, "save file load");
            return;
        }
    }

    const uint64_t added = g_candidate & ~g_last;
    const uint64_t removed = g_last & ~g_candidate;
    if (removed != 0) {
        // A save switch or another wholesale replacement: re-baseline without
        // firing, even when only one new bit happens to be set.
        rebaseline(g_candidate, "checklist replaced");
        return;
    }
    if (g_candidate == kAllTasks && g_last == 0) {
        // Only a loaded 100% file (or the display init) jumps 0 -> all ones.
        // A live run cannot complete every task in one step.
        rebaseline(g_candidate, "all-tasks snapshot");
        return;
    }

    if (added == 0) return;

    // A handful of tasks can share one results screen (gold star, ten
    // Kirbys, fruit...). A much larger additive jump is the Checklist
    // screen's all-ones display copy or a failed save-load signal, so
    // baseline it instead of unlocking a page at once.
    if (popcount64(added) > 4) {
        rebaseline(g_candidate, "large additive jump");
        return;
    }

    for (int index = 0; index < kChecklistCount; ++index) {
        if (added & (1ull << index)) fire(index);
    }
    g_last = g_candidate;
}
