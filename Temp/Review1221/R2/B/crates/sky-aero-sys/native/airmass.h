#ifndef SKY_AIRMASS_H
#define SKY_AIRMASS_H
#include "AeroPhysicsCore.h"

// Private C functions. No SIMD objects cross the Rust boundary.
AeroAtmosphereState sky_local_air(const AeroAircraftModel *model, float height);
float sky_calibrated_speed(float mach, float pressure);
void sky_start_phase(AeroThruster *engine, float ambientK, unsigned tick);
#endif
