#include "AeroPhysicsCore.h"
#include <math.h>

AeroAtmosphereState aero_atmosphere_isa_with_offset(
    float altitudeMetersMSL,
    float isaTempOffsetK,
    simd_float3 windWorld
) {
    // Validated 4-layer ISA 1976 atmosphere from -500 m up to 47,000 m stratopause
    float h = altitudeMetersMSL;
    if (!isfinite(h)) {
        h = 0.0f;
    } else if (h < -500.0f) {
        h = -500.0f;
    } else if (h > 47000.0f) {
        h = 47000.0f;
    }

    const float T_SL   = 288.15f;
    const float P_SL   = 101325.0f;
    const float RHO_SL = 1.2250f;
    const float R_AIR  = 287.05287f;
    const float GAMMA  = 1.4f;
    const float G0     = AERO_STANDARD_GRAVITY;

    float tIsa = T_SL;
    float pressurePa = P_SL;

    if (h <= 11000.0f) {
        // Layer 0: Troposphere (-6.5 K/km)
        const float L0 = -0.0065f;
        tIsa = T_SL + L0 * h;
        pressurePa = P_SL * powf(tIsa / T_SL, -G0 / (R_AIR * L0));
    } else if (h <= 20000.0f) {
        // Layer 1: Tropopause / Lower Stratosphere (isothermal 216.65 K)
        const float T1 = 216.65f;
        const float P1 = 22632.06f;
        tIsa = T1;
        pressurePa = P1 * expf(-G0 * (h - 11000.0f) / (R_AIR * T1));
    } else if (h <= 32000.0f) {
        // Layer 2: Mid Stratosphere (+1.0 K/km)
        const float T2 = 216.65f;
        const float P2 = 5474.889f;
        const float L2 = 0.0010f;
        tIsa = T2 + L2 * (h - 20000.0f);
        pressurePa = P2 * powf(tIsa / T2, -G0 / (R_AIR * L2));
    } else {
        // Layer 3: Upper Stratosphere (+2.8 K/km up to 47 km)
        const float T3 = 228.65f;
        const float P3 = 868.0187f;
        const float L3 = 0.0028f;
        tIsa = T3 + L3 * (h - 32000.0f);
        pressurePa = P3 * powf(tIsa / T3, -G0 / (R_AIR * L3));
    }

    float dT = isfinite(isaTempOffsetK) ? fminf(fmaxf(isaTempOffsetK, -45.0f), 45.0f) : 0.0f;
    float temperatureK = fmaxf(150.0f, tIsa + dT);

    float densityKgM3     = pressurePa / (R_AIR * temperatureK);
    float speedOfSoundMps = sqrtf(GAMMA * R_AIR * temperatureK);

    // Sutherland's formula for air dynamic viscosity mu(T)
    const float MU0  = 1.716e-5f;
    const float TREF = 273.15f;
    const float SUTH = 110.4f;
    float dynamicViscosityPaS = MU0 * powf(temperatureK / TREF, 1.5f) * ((TREF + SUTH) / (temperatureK + SUTH));

    AeroAtmosphereState state;
    state.temperatureK        = temperatureK;
    state.pressurePa          = pressurePa;
    state.densityKgM3         = densityKgM3;
    state.speedOfSoundMps     = speedOfSoundMps;
    state.densityRatioSigma   = densityKgM3 / RHO_SL;
    state.pressureRatioDelta  = pressurePa / P_SL;
    state.tempRatioTheta      = temperatureK / T_SL;
    state.dynamicViscosityPaS = dynamicViscosityPaS;
    state.windVelocityWorld   = windWorld;
    state.skySectionFlow      = false;
    return state;
}

AeroAtmosphereState aero_atmosphere_isa(float altitudeMetersMSL, simd_float3 windWorld) {
    return aero_atmosphere_isa_with_offset(altitudeMetersMSL, 0.0f, windWorld);
}

float aero_airdata_calibrated_airspeed_mps(float machNumber, float staticPressurePa) {
    float M = (isfinite(machNumber) && machNumber > 0.0f) ? machNumber : 0.0f;
    float P = (isfinite(staticPressurePa) && staticPressurePa > 1.0f) ? staticPressurePa : 101325.0f;
    if (M < 1e-4f) {
        return 0.0f;
    }

    // Impact pressure qc (Pa): subsonic isentropic vs supersonic Rayleigh normal-shock pitot formula
    float qc = 0.0f;
    if (M <= 1.0f) {
        qc = P * (powf(1.0f + 0.2f * M * M, 3.5f) - 1.0f);
    } else {
        float m2 = M * M;
        float m7 = m2 * m2 * m2 * M;
        float denom = powf(7.0f * m2 - 1.0f, 2.5f);
        qc = P * ((166.92158f * m7) / fmaxf(denom, 1e-4f) - 1.0f);
    }

    const float P_SL = 101325.0f;
    const float A_SL = 340.294f;
    float term = powf(fmaxf(0.0f, qc / P_SL) + 1.0f, 2.0f / 7.0f) - 1.0f;
    return A_SL * sqrtf(5.0f * fmaxf(0.0f, term));
}
