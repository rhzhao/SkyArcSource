#ifndef SKY_ARC_HOST_H
#define SKY_ARC_HOST_H
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
// One game per stepping thread. Matrices are column-major, metres, XYZW.
typedef struct { float attitude[4], seatFromHead[16], headFromEye[16], projection[16]; } ArcEye;
typedef struct { float viewProjection[16], origin[3]; uint32_t valid; } ArcCamera;
typedef struct { float axes[3], throttleRate; uint32_t flags; } ArcControls;
typedef struct {
    uint32_t tick, end;
    float position[3], attitude[4], speed, clearance, lever, gear;
} ArcFrame;
enum { ARC_REPLAY = 0, ARC_LIVE = 1, ARC_AIR_BRAKE = 2, ARC_BRAKE = 4, ARC_GEAR_UP = 8, ARC_GEAR_DOWN = 16 };
enum { ARC_BAY = 0, ARC_TAKEOFF = 1, ARC_APPROACH = 2, ARC_ROLLOUT = 3 };
enum { ARC_WEB = 0, ARC_ARCADE = 1, ARC_SIM = 2 };
// Returns script length or zero. Feed inputs on the same thread at 120 Hz.
uint32_t arc_begin(uint32_t scene, uint32_t profile);
// Zero tick means invalid controls, uninitialized or ended. ARC_LIVE takes over.
ArcFrame arc_tick(ArcControls controls);
void arc_close(void);
// Pure function. Invoke once per predicted eye from the same game snapshot.
ArcCamera arc_camera(ArcEye eye);
#ifdef __cplusplus
}
#endif
#endif
