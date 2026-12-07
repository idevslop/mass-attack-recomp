#pragma once

#ifdef __cplusplus
extern "C" {
#endif

/* Recomp Achievements bridge. Safe to call in every build: without
 * RL_SESSION the SDK is a no-op and the events are only logged. */
void kma_achievements_init(void);
void kma_achievements_frame(void);
void kma_achievements_state_loaded(void);

#ifdef __cplusplus
}
#endif
