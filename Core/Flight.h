#ifndef SKYARC_FLIGHT_H
#define SKYARC_FLIGHT_H
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif

typedef struct Flight Flight;
typedef struct { float roll, pitch, throttle; } Stick;
typedef struct { float x, y, z, bank, pitch, heading, speed; } Pose;
typedef struct { float x, y, z, radius; } Gate;
enum { RouteLength = 8 };
enum { WorldHalfX = 10800, WorldMinZ = -13100, WorldMaxZ = 17300, RegionCount = 4 };
enum { ModeRace, ModeRunway, ModeLanding, ModeExplore };
enum { Airborne, Rolling, Climbing, Approach, Braking, Parked };
enum { NoFault, MissedRing, TerrainContact, MapLimit, MissedRunway };
typedef struct {
    Pose pose;
    Gate target;
    int32_t passed, finished, retries;
    float seconds;
    int32_t stage, lastFault;
    float gear, landingOffset;
} Snapshot;

Flight *flightCreate(void);
void flightDestroy(Flight *);
void flightReset(Flight *);
void flightBegin(Flight *, int32_t mode);
// Begin a fresh exploration at the chosen location. Ignored in other modes.
void flightSetRegion(Flight *, int32_t region);
Pose regionPose(int32_t region);
Snapshot flightUpdate(Flight *, Stick, double elapsed);
Gate routeGate(int32_t index);
float groundHeight(float x, float z);
#ifdef __cplusplus
}
#endif
#endif
