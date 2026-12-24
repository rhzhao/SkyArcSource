#ifndef SKY_BRIDGE_H
#define SKY_BRIDGE_H
#include <stdint.h>
#include <stddef.h>

#define SKY_ABI_VERSION 2u
#define SKY_CHANNELS 76u
typedef struct SkyAero SkyAero;
typedef struct {
    float x, y, z, heading_deg, speed, fuel_fraction, temperature_k_delta, ground_y;
    uint32_t grounded;
} SkyLaunch;
typedef struct {
    float pitch, roll, yaw, throttle, air_brake, wheel_brake;
    uint32_t gear, sas, smooth_trim;
} SkyControls;

// No platform vector types cross the ABI. The creator owns the returned
// instance. All pointers in other calls are borrowed only for that call.
int sky_check_abi(uint32_t version, size_t launch_size, size_t controls_size,
                  size_t align_launch, size_t align_controls, size_t channels);
typedef float (*SkyHeight)(float x, float z);
SkyAero *sky_create(const SkyLaunch *launch, SkyHeight query);
void sky_destroy(SkyAero *plane);
void sky_profile(SkyAero *plane, uint32_t mode);
void sky_step(SkyAero *plane, const SkyControls *inputs);
void sky_snapshot(const SkyAero *plane, float out[SKY_CHANNELS]);
float sky_density(const SkyAero *plane, float altitude);
void sky_environment(SkyAero *plane, float east, float up, float south, float humidity);
void sky_cold_start(SkyAero *plane);
void sky_airdata(const SkyAero *plane, float altitude, float mach, float output[5]);
void sky_motion(SkyAero *plane, const float state[SKY_CHANNELS]);
void sky_body(SkyAero *plane, const float state[SKY_CHANNELS]);
void sky_hold(SkyAero *plane, uint32_t enabled);
void sky_fuel(SkyAero *plane, float fraction);
void sky_temperature(SkyAero *plane, float delta);
#endif
