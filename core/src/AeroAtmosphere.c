#include "AeroPhysicsCore.h"
#include <math.h>

AeroAtmosphereState aero_atmosphere_isa(float altitudeMetersMSL, simd_float3 windWorld) {
    // Clamp altitude to valid ISA lower-atmosphere domain [0, 25000] m
    float h = altitudeMetersMSL;
    if (!isfinite(h) || h < 0.0f) {
        h = 0.0f;
    } else if (h > 25000.0f) {
        h = 25000.0f;
    }

    const float T0    = 288.15f;     // Sea-level standard temperature (K)
    const float P0    = 101325.0f;   // Sea-level standard pressure (Pa)
    const float LAPSE = 0.0065f;     // Troposphere temperature lapse rate (K/m)
    const float H_TROP = 11000.0f;   // Tropopause altitude (m)
    const float R_AIR = 287.05287f;  // Specific gas constant for dry air (J/(kg*K))
    const float GAMMA = 1.4f;        // Adiabatic index for dry air
    const float G0    = AERO_STANDARD_GRAVITY;

    float temperatureK = T0;
    float pressurePa   = P0;

    const float expFactor = G0 / (R_AIR * LAPSE);

    if (h <= H_TROP) {
        temperatureK = T0 - LAPSE * h;
        pressurePa   = P0 * powf(temperatureK / T0, expFactor);
    } else {
        const float tTrop = T0 - LAPSE * H_TROP; // 216.65 K
        const float pTrop = P0 * powf(tTrop / T0, expFactor);
        temperatureK = tTrop;
        pressurePa   = pTrop * expf(-G0 * (h - H_TROP) / (R_AIR * tTrop));
    }

    const float densityKgM3     = pressurePa / (R_AIR * temperatureK);
    const float speedOfSoundMps = sqrtf(GAMMA * R_AIR * temperatureK);

    AeroAtmosphereState state;
    state.temperatureK      = temperatureK;
    state.pressurePa        = pressurePa;
    state.densityKgM3       = densityKgM3;
    state.speedOfSoundMps   = speedOfSoundMps;
    state.windVelocityWorld = windWorld;
    return state;
}
