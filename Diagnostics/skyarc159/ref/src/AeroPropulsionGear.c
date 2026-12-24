#include "AeroPhysicsCore.h"
#include <math.h>

static float aero_pg_clampf(float x, float lo, float hi) {
    if (x < lo) return lo;
    if (x > hi) return hi;
    return x;
}

static float aero_pg_min_abs_signed(float a, float b) {
    return (fabsf(a) < fabsf(b)) ? a : b;
}

// Internal linkage prototypes shared with AeroAircraft.c
void aero_thruster_update_fadec_detailed(
    AeroThruster *thruster,
    float throttleInput,
    float pitchVectorCmd,
    float yawVectorCmd,
    const AeroAtmosphereState *atmo,
    float machNumber,
    bool weightOnWheels,
    bool fuelStarved,
    float dt
);

simd_float3 aero_thruster_evaluate_thermodynamics(
    AeroThruster *thruster,
    const AeroAtmosphereState *atmo,
    float trueAirspeedMps,
    float machNumber,
    float alphaRad,
    float betaRad
);

void aero_gear_evaluate_and_apply(
    AeroLandingGear *gear,
    AeroRigidBody *body,
    float gearDeployRatio,
    float yawPedal,
    float wheelBrake,
    float dt,
    AeroGroundQueryFn groundFn,
    void *groundContext
);

// Caret S-Duct Supersonic Inlet Total Pressure Recovery eta_r(Mach, AoA, Beta)
static float aero_inlet_pressure_recovery(float mach, float alphaRad, float betaRad) {
    float M = fmaxf(0.0f, mach);
    float etaMach = 0.988f;
    if (M <= 1.0f) {
        etaMach = 0.988f - 0.014f * M * M;
    } else {
        // MIL-E-5008B / Caret oblique-shock + terminal normal-shock recovery
        float shockLoss = 0.072f * powf(M - 1.0f, 1.35f);
        etaMach = 0.974f * fmaxf(0.32f, 1.0f - shockLoss);
    }

    // High-AoA & high-sideslip S-duct flow distortion loss
    float absA = fabsf(alphaRad);
    float absB = fabsf(betaRad);
    float etaDistort = 1.0f;
    if (absA > 0.48f) {
        float ex = absA - 0.48f;
        etaDistort *= fmaxf(0.74f, 1.0f - 0.30f * ex * ex);
    }
    if (absB > 0.22f) {
        float exB = absB - 0.22f;
        etaDistort *= fmaxf(0.78f, 1.0f - 0.45f * exB * exB);
    }
    return aero_pg_clampf(etaMach * etaDistort, 0.25f, 0.995f);
}

void aero_thruster_update_fadec_detailed(
    AeroThruster *thruster,
    float throttleInput,
    float pitchVectorCmd,
    float yawVectorCmd,
    const AeroAtmosphereState *atmo,
    float machNumber,
    bool weightOnWheels,
    bool fuelStarved,
    float dt
) {
    if (!thruster) {
        return;
    }

    float M = (isfinite(machNumber) && machNumber > 0.0f) ? machNumber : 0.0f;
    float pCmd = aero_pg_clampf(pitchVectorCmd, -1.0f, 1.0f);
    float yCmd = aero_pg_clampf(yawVectorCmd, -1.0f, 1.0f);
    thruster->nozzlePitchRad = pCmd * thruster->maxPitchVectorRad;
    thruster->nozzleYawRad   = yCmd * thruster->maxYawVectorRad;

    if (fuelStarved) {
        thruster->flamedOut = true;
        float windN1 = 8.0f + 24.0f * fminf(M, 1.4f);
        float windN2 = 12.0f + 26.0f * fminf(M, 1.4f);
        float ambC   = (atmo ? (atmo->temperatureK * (1.0f + 0.2f * M * M)) : 288.15f) - 273.15f;

        if (dt > 0.0f && isfinite(dt)) {
            thruster->afterburnerRatio = fmaxf(0.0f, thruster->afterburnerRatio - 14.0f * dt);
            thruster->currentSpool     = fmaxf(0.0f, thruster->currentSpool - 1.2f * dt);
            thruster->n1FanPct        += (windN1 - thruster->n1FanPct) * fminf(1.0f, 1.1f * dt);
            thruster->n2CorePct       += (windN2 - thruster->n2CorePct) * fminf(1.0f, 1.3f * dt);
            thruster->egtCelsius      += (ambC - thruster->egtCelsius) * fminf(1.0f, 0.8f * dt);
        } else {
            thruster->afterburnerRatio = 0.0f;
            thruster->currentSpool     = 0.0f;
            thruster->n1FanPct         = windN1;
            thruster->n2CorePct        = windN2;
            thruster->egtCelsius       = ambC;
        }
        return;
    }

    thruster->flamedOut = false;
    float throttle = aero_pg_clampf(throttleInput, 0.0f, 1.0f);

    // FADEC Idle Governor:
    // Ground idle = ~4.2% dry thrust (~63% N2 core); Flight idle schedules higher at high Mach/Alt
    // to preserve compressor surge margin and rapid combat spool-up response!
    float idleSpoolFloor = weightOnWheels
        ? 0.085f
        : (0.065f + 0.055f * aero_pg_clampf(M, 0.0f, 1.25f));

    // 0.0 .. 0.80 = Idle-to-100% Military Dry power; > 0.805 lights 5-zone Afterburner
    float dryNorm     = aero_pg_clampf(throttle / 0.80f, 0.0f, 1.0f);
    float targetSpool = idleSpoolFloor + (1.0f - idleSpoolFloor) * dryNorm;
    float rawAB       = (throttle > 0.805f) ? aero_pg_clampf((throttle - 0.805f) / 0.195f, 0.0f, 1.0f) : 0.0f;

    if (dt > 0.0f && isfinite(dt)) {
        float baseRate = fmaxf(thruster->spoolRatePerSec, 0.25f);

        // Non-linear dual-spool inertia & compressor surge-margin schedule:
        // Spooling up from low idle (< 0.35) is noticeably slower than 75% -> 100% combat band;
        // thin high-altitude air (low delta_t2) slightly slows compressor acceleration.
        float deltaT2 = 1.0f;
        if (atmo) {
            deltaT2 = atmo->pressureRatioDelta * powf(1.0f + 0.2f * M * M, 3.5f);
        }
        float altDensityAccel = aero_pg_clampf(powf(fmaxf(deltaT2, 0.08f), 0.18f), 0.62f, 1.15f);

        bool spoolingUp = (targetSpool > thruster->currentSpool);
        float bandGain = 1.0f;
        if (spoolingUp) {
            // Low-RPM core surge limit vs snappy upper-band combat response
            bandGain = (0.52f + 0.86f * sqrtf(aero_pg_clampf(thruster->currentSpool, 0.02f, 1.0f))) * altDensityAccel;
        } else {
            // Fast fuel-cut deceleration
            bandGain = 1.45f;
        }

        float alphaDry = fminf(1.0f, baseRate * bandGain * dt);
        thruster->currentSpool += (targetSpool - thruster->currentSpool) * alphaDry;
        thruster->currentSpool  = aero_pg_clampf(thruster->currentSpool, 0.0f, 1.0f);

        // FADEC Afterburner Interlock: AB fuel spray bars only ignite once HP core N2 >= ~94% (spool >= 0.84)
        float permittedAB = (thruster->currentSpool >= 0.84f) ? rawAB : 0.0f;
        float abRate      = (permittedAB > thruster->afterburnerRatio) ? (baseRate * 2.4f) : (baseRate * 4.5f);
        thruster->afterburnerRatio += (permittedAB - thruster->afterburnerRatio) * fminf(1.0f, abRate * dt);
    } else {
        thruster->currentSpool     = targetSpool;
        thruster->afterburnerRatio = rawAB;
    }

    if (rawAB == 0.0f && thruster->afterburnerRatio < 1e-4f) {
        thruster->afterburnerRatio = 0.0f;
    } else {
        thruster->afterburnerRatio = aero_pg_clampf(thruster->afterburnerRatio, 0.0f, 1.0f);
    }

    // Derive physical N2 HP core RPM (63% idle -> 100% MIL) & N1 LP fan RPM (28% idle -> 100%+ MIL)
    float s = thruster->currentSpool;
    float thetaT2 = atmo ? (atmo->tempRatioTheta * (1.0f + 0.2f * M * M)) : 1.0f;
    float coldCorrBoost = aero_pg_clampf(1.0f / sqrtf(fmaxf(thetaT2, 0.5f)), 0.94f, 1.035f);

    thruster->n2CorePct  = (62.0f + 38.0f * powf(s, 0.58f));
    thruster->n1FanPct   = (27.0f + 73.0f * powf(s, 0.78f)) * coldCorrBoost;
    thruster->egtCelsius = 415.0f + 475.0f * powf(s, 0.85f) + 85.0f * thruster->afterburnerRatio;
}

simd_float3 aero_thruster_evaluate_thermodynamics(
    AeroThruster *thruster,
    const AeroAtmosphereState *atmo,
    float trueAirspeedMps,
    float machNumber,
    float alphaRad,
    float betaRad
) {
    if (!thruster || !atmo) {
        return simd_make_float3(0.0f, 0.0f, 0.0f);
    }

    float M  = (isfinite(machNumber) && machNumber > 0.0f) ? machNumber : 0.0f;
    float V0 = (isfinite(trueAirspeedMps) && trueAirspeedMps > 0.0f) ? trueAirspeedMps : (M * atmo->speedOfSoundMps);

    // 1. Stagnation (Total) Temperature & Pressure at Compressor Face (Station 2)
    float ramTempRatio = 1.0f + 0.2f * M * M;
    float ramPresRatio = powf(ramTempRatio, 3.5f); // gamma/(gamma-1) = 3.5 for air

    float Tt2     = atmo->temperatureK * ramTempRatio;
    float thetaT2 = Tt2 / 288.15f;
    float etaR    = aero_inlet_pressure_recovery(M, alphaRad, betaRad);
    float deltaT2 = atmo->pressureRatioDelta * ramPresRatio * etaR;

    thruster->inletRecoveryEta = etaR;

    // 2. FADEC Compressor/Turbine High-Mach Thermal Limiter (protects HP turbine above Tt2 > 385 K / ~Mach 2.0+)
    float thermalProtect = 1.0f;
    if (Tt2 > 385.0f) {
        thermalProtect = aero_pg_clampf(1.0f - (Tt2 - 385.0f) / 110.0f, 0.20f, 1.0f);
    }

    // 3. Swallowed Air Mass Flow Rate m_dot_air (kg/s)
    // Calibrated against sea-level static 100% MIL (deltaT2_SL = etaR_SL = 0.988, thetaT2_SL = 1.0)
    float mDotDesign = (thruster->designAirMassFlowKgS > 10.0f) ? thruster->designAirMassFlowKgS : 124.0f;
    float corrFlow   = aero_pg_clampf(1.0f / sqrtf(fmaxf(thetaT2, 0.45f)), 0.70f, 1.10f);

    float sEff = aero_pg_clampf(thruster->currentSpool * thermalProtect, 0.0f, 1.0f);
    float airflowSpoolFrac = thruster->flamedOut
        ? (0.14f + 0.20f * fminf(M, 1.5f))
        : (0.24f + 0.76f * powf(sEff, 0.62f));

    float mDotAir = mDotDesign * (deltaT2 / 0.988f) * corrFlow * airflowSpoolFrac;

    // 4. 2D Convergent-Divergent (C-D) Nozzle Isentropic Expansion & Gross Thrust F_g
    // Reference SL static effective exhaust velocities: V_e_dry_SL = F_dry_SL / mDotDesign
    float veDrySL  = thruster->maxDryThrustSL_N / mDotDesign;
    float veABIncr = thruster->maxAfterburnerSL_N / mDotDesign;

    float grossThrustN = 0.0f;
    if (thruster->flamedOut) {
        // Unlit windmilling core internal pressure drop: exhaust exits slower than V0 -> pure ram drag!
        grossThrustN = mDotAir * (0.60f * V0);
    } else {
        // Engine core pressure ratio pi_eng: ~1.22 at idle -> 3.90 at 100% MIL
        float piEng = 1.18f + 2.72f * powf(sEff, 1.12f);
        float npr   = fmaxf(1.03f, piEng * etaR * ramPresRatio);

        // Isentropic C-D nozzle expansion ratio normalized to SL static 100% MIL (NPR_ref = 3.90 * 0.988 = 3.8532)
        // gamma_exhaust ~ 1.33 -> (gamma - 1)/gamma = 0.24812
        const float EXP_K     = 0.24812f;
        const float DENOM_REF = 1.0f - powf(3.8532f, -EXP_K); // 0.28466
        float numExp          = fmaxf(0.01f, 1.0f - powf(npr, -EXP_K));
        float nozzleExpGain   = sqrtf(numExp / DENOM_REF);

        // Core thermal energy schedule: ensures exact F_dry_SL at sEff=1.0, NPR=NPR_ref
        float coreEnergyFrac = powf(sEff, 0.69f);
        float abEff          = thruster->afterburnerRatio * thermalProtect;
        float veEffective    = nozzleExpGain * (veDrySL * coreEnergyFrac + veABIncr * abEff);

        grossThrustN = mDotAir * veEffective;
    }

    // 5. Inlet Momentum Ram Drag (F_ram = m_dot_air * V0) & Installed Net Thrust (F_net = F_g - F_ram)
    // Note: F_net naturally dips ~6-8% during early takeoff roll (0 -> 180 kt), rises strongly in supersonic
    // ram supercruise, and becomes NEGATIVE (engine ram braking!) when chopping throttle to idle at high speed!
    float ramDragN   = mDotAir * V0;
    float netThrustN = grossThrustN - ramDragN;

    // 6. Thermodynamic TSFC & Instantaneous Fuel Flow Rate (kg/s)
    float fuelFlowKgS = 0.0f;
    float tsfc        = 0.0f;
    if (!thruster->flamedOut) {
        float tsfcDry = (thruster->tsfcDryBaseKgNs > 1e-7f) ? thruster->tsfcDryBaseKgNs : 2.20e-5f;
        float tsfcAB  = (thruster->tsfcAfterburnerKgNs > 1e-7f) ? thruster->tsfcAfterburnerKgNs : 6.10e-5f;

        // Cold stratosphere improves Brayton thermal efficiency (~sqrt(thetaT2)), Mach ram increases fuel burn
        float cycleFactor = sqrtf(fmaxf(thetaT2, 0.55f)) * (1.0f + 0.10f * M);
        float abBlend     = powf(thruster->afterburnerRatio, 1.12f);
        tsfc = (tsfcDry * (0.88f + 0.12f * sEff) + (tsfcAB - tsfcDry) * abBlend) * cycleFactor;

        // Fuel burn continues at flight idle even when F_net <= 0 due to ram drag
        float equivCombustorThrust = fmaxf(netThrustN, 0.16f * grossThrustN + 1800.0f);
        fuelFlowKgS = tsfc * equivCombustorThrust;
    }

    // 7. 2D/3D Thrust Vectoring Force Vector in Body Space
    // Note: Only positive nozzle momentum participates in exhaust vectoring; inlet ram drag acts purely along airflow (-Z/+Z)
    float cp = cosf(thruster->nozzlePitchRad);
    float sp = sinf(thruster->nozzlePitchRad);
    float cy = cosf(thruster->nozzleYawRad);
    float sy = sinf(thruster->nozzleYawRad);

    simd_float3 nozzleReactionDir = simd_make_float3(-cp * sy, -sp, -cp * cy);
    simd_float3 ramDragBody       = simd_make_float3(0.0f, 0.0f, +ramDragN); // +Z = Aft drag opposing forward motion
    simd_float3 forceBody         = nozzleReactionDir * grossThrustN + ramDragBody;

    thruster->airMassFlowKgS      = mDotAir;
    thruster->grossThrustN        = grossThrustN;
    thruster->ramDragN            = ramDragN;
    thruster->currentThrustN      = netThrustN;
    thruster->fuelFlowKgS         = fuelFlowKgS;
    thruster->instantTSFC         = tsfc;
    thruster->lastThrustForceBody = forceBody;
    return forceBody;
}

void aero_gear_evaluate_and_apply(
    AeroLandingGear *gear,
    AeroRigidBody *body,
    float gearDeployRatio,
    float yawPedal,
    float wheelBrake,
    float dt,
    AeroGroundQueryFn groundFn,
    void *groundContext
) {
    if (!gear || !body) {
        return;
    }

    if (gearDeployRatio <= 0.5f) {
        gear->onGround              = false;
        gear->compressionM          = 0.0f;
        gear->lastContactForceWorld = simd_make_float3(0.0f, 0.0f, 0.0f);
        return;
    }

    simd_float3 wheelUncompressedBody = gear->localMountPos + simd_make_float3(0.0f, -gear->strutLengthM, 0.0f);
    simd_float3 wheelOffsetWorld      = simd_act(body->orientation, wheelUncompressedBody - body->centerOfMassBody);
    simd_float3 wheelPosWorld         = body->positionWorld + wheelOffsetWorld;

    float groundHeightY      = 0.0f;
    simd_float3 groundNormal = simd_make_float3(0.0f, 1.0f, 0.0f);
    if (groundFn != NULL) {
        groundFn(wheelPosWorld.x, wheelPosWorld.z, groundContext, &groundHeightY, &groundNormal);
        float nLen = simd_length(groundNormal);
        groundNormal = (nLen > 1e-5f) ? (groundNormal / nLen) : simd_make_float3(0.0f, 1.0f, 0.0f);
    }

    float penetration = (groundHeightY - wheelPosWorld.y) * fmaxf(0.1f, groundNormal.y);
    if (!(penetration > 0.0f) || !isfinite(penetration)) {
        gear->onGround              = false;
        gear->compressionM          = 0.0f;
        gear->lastContactForceWorld = simd_make_float3(0.0f, 0.0f, 0.0f);
        return;
    }

    gear->onGround = true;
    float comp = fminf(penetration, gear->strutLengthM * 0.95f);
    gear->compressionM = comp;

    simd_float3 contactLocalBody = gear->localMountPos + simd_make_float3(0.0f, -(gear->strutLengthM - comp), 0.0f);
    simd_float3 rContactWorld    = simd_act(body->orientation, contactLocalBody - body->centerOfMassBody);
    simd_float3 omegaWorld       = simd_act(body->orientation, body->angularVelocityBody);
    simd_float3 vContactWorld    = body->velocityWorld + simd_cross(omegaWorld, rContactWorld);

    // Progressive oleo-pneumatic gas spring stiffness (stiffens smoothly under heavy fuel load near bottom-out)
    float strokeFrac = comp / fmaxf(gear->strutLengthM, 0.2f);
    float oleoGain   = 1.0f + 0.55f * strokeFrac * strokeFrac;
    float vNormal    = simd_dot(vContactWorld, groundNormal);
    // Engage damping progressively on compression. Retain rebound damping.
    float ramp = gear->progressiveContact && vNormal < 0.0f ? fminf(1.0f, comp / 0.115f) : 1.f;
    if (gear->progressiveContact && vNormal < 0.f)
        vNormal = 3.2f * tanhf(vNormal / 3.2f);
    float fNormal = (gear->springStiffnessNpm * oleoGain) * comp
                  - gear->damperNsPm * (ramp * ramp * (3.f - 2.f * ramp)) * vNormal;
    if (fNormal < 0.0f) {
        fNormal = 0.0f;
    }
    float maxNormalCap = body->massKg * AERO_STANDARD_GRAVITY * 6.0f;
    if (fNormal > maxNormalCap) {
        fNormal = maxNormalCap;
    }

    // Nosewheel steering fades smoothly at high groundspeed for directional stability
    float groundSpeed = simd_length(body->velocityWorld);
    float steerFade   = 1.0f / (1.0f + (groundSpeed / 32.0f) * (groundSpeed / 32.0f));
    float steerAngle  = aero_pg_clampf(yawPedal, -1.0f, 1.0f) * gear->maxSteerRad * steerFade;

    simd_float3 wheelFwdBody = simd_make_float3(sinf(steerAngle), 0.0f, -cosf(steerAngle));
    simd_float3 fwdWorld     = simd_act(body->orientation, wheelFwdBody);
    fwdWorld -= groundNormal * simd_dot(fwdWorld, groundNormal);
    float fwdLen = simd_length(fwdWorld);
    fwdWorld = (fwdLen > 1e-5f) ? (fwdWorld / fwdLen) : simd_make_float3(0.0f, 0.0f, -1.0f);

    simd_float3 rightWorld = simd_cross(fwdWorld, groundNormal);
    float rightLen = simd_length(rightWorld);
    rightWorld = (rightLen > 1e-5f) ? (rightWorld / rightLen) : simd_make_float3(1.0f, 0.0f, 0.0f);

    float vRoll = simd_dot(vContactWorld, fwdWorld);
    float vLat  = simd_dot(vContactWorld, rightWorld);

    float dtSafe    = (isfinite(dt) && dt > 1e-4f) ? dt : AERO_DEFAULT_DT;
    float massShare = body->massKg * 0.34f;

    float brakeNorm    = aero_pg_clampf(wheelBrake, 0.0f, 1.0f);
    float muLong       = gear->rollingFriction + brakeNorm * gear->brakeFriction;
    float fLongCoulomb = -(muLong * fNormal) * tanhf(vRoll / 0.45f);
    float fLongImpulse = -(massShare * vRoll) / dtSafe;
    float fLong        = aero_pg_min_abs_signed(fLongCoulomb, fLongImpulse);

    float fLatCoulomb  = -(gear->lateralGrip * fNormal) * tanhf(vLat / 0.35f);
    float fLatImpulse  = -(massShare * vLat) / dtSafe;
    float fLat         = aero_pg_min_abs_signed(fLatCoulomb, fLatImpulse);

    simd_float3 fContactWorld   = groundNormal * fNormal + fwdWorld * fLong + rightWorld * fLat;
    gear->lastContactForceWorld = fContactWorld;

    simd_float3 fContactBody = simd_act(simd_conjugate(body->orientation), fContactWorld);
    aero_body_add_force_at_local_point(body, fContactBody, contactLocalBody);
}
