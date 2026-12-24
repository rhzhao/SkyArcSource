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
typedef struct {
    Pose pose;
    Gate target;
    int32_t passed, finished, retries;
    float seconds;
} Snapshot;

Flight *flightCreate(void);
void flightDestroy(Flight *);
void flightReset(Flight *);
Snapshot flightUpdate(Flight *, Stick, double elapsed);
Gate routeGate(int32_t index);
float groundHeight(float x, float z);
#ifdef __cplusplus
}
#endif
#endif
