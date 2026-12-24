#include "AeroPhysicsCore.h"
#include <math.h>
#include <stdlib.h>
#include <string.h>

#ifndef M_PI
#define M_PI 3.14159265358979323846
#endif

// Internal helpers implemented in AeroPropulsionGear.c
void aero_thruster_update_fadec(
    AeroThruster *thruster,
    float throttleInput,
    float pitchVectorCmd,
    float yawVectorCmd,
    float dt
);

simd_float3 aero_thruster_evaluate_force(
    AeroThruster *thruster,
    const AeroAtmosphereState *atmo,
    float machNumber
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

static float aero_ac_clampf(float x, float lo, float hi) {
    if (x < lo) return lo;
    if (x > hi) return hi;
    return x;
}

static simd_quatf aero_ac_normalize_quat(simd_quatf q) {
    float len = simd_length(q.vector);
    if (!isfinite(len) || len < 1e-7f) {
        return simd_quaternion(0.0f, 0.0f, 0.0f, 1.0f);
    }
    simd_quatf out;
    out.vector = q.vector / len;
    return out;
}

typedef struct {
    simd_float3 dPosWorld;
    simd_float3 dVelWorld;
    simd_float4 dQuatVec;
    simd_float3 dOmegaBody;
} AeroRK4Derivative;

static void aero_aircraft_accumulate_forces_on_body(
    AeroAircraftModel *ac,
    AeroRigidBody *evalBody,
    float yawPedal,
    float wheelBrake,
    float dt,
    AeroGroundQueryFn groundFn,
    void *groundContext,
    bool commitComponentTelemetry
) {
    aero_body_clear_forces(evalBody);

    AeroAtmosphereState atmo = aero_atmosphere_isa(evalBody->positionWorld.y, ac->ambientWindWorld);
    simd_float3 vAirWorld    = evalBody->velocityWorld - ac->ambientWindWorld;
    float tas                = simd_length(vAirWorld);
    float mach               = (atmo.speedOfSoundMps > 1.0f) ? (tas / atmo.speedOfSoundMps) : 0.0f;

    // 1. Aerodynamic surface elements
    for (uint32_t i = 0; i < ac->surfaceCount; ++i) {
        if (commitComponentTelemetry) {
            simd_float3 fBody = aero_surface_evaluate_force(
                &ac->surfaces[i],
                evalBody,
                &atmo,
                mach,
                ac->actuatedAirbrake
            );
            aero_body_add_force_at_local_point(evalBody, fBody, ac->surfaces[i].localPosition);
        } else {
            AeroSurfaceElement tempSurf = ac->surfaces[i];
            simd_float3 fBody = aero_surface_evaluate_force(
                &tempSurf,
                evalBody,
                &atmo,
                mach,
                ac->actuatedAirbrake
            );
            aero_body_add_force_at_local_point(evalBody, fBody, tempSurf.localPosition);
        }
    }

    // Parasitic landing-gear drag when deployed in flight
    if (ac->gearDeployRatio > 0.02f && tas > 1.0f) {
        simd_float3 vAirBody = simd_act(simd_conjugate(evalBody->orientation), vAirWorld);
        float vBodyLen       = simd_length(vAirBody);
        if (vBodyLen > 1.0f) {
            float qDyn          = 0.5f * atmo.densityKgM3 * vBodyLen * vBodyLen;
            float gearDragArea  = 1.15f * ac->gearDeployRatio; // Cd*S (m^2)
            simd_float3 fGearDrag = (-vAirBody / vBodyLen) * (qDyn * gearDragArea);
            aero_body_add_force_at_local_point(evalBody, fGearDrag, simd_make_float3(0.0f, -0.45f, 0.20f));
        }
    }

    // 2. Twin F119-PW-100 thrusters + 2D TVC
    for (uint32_t i = 0; i < ac->thrusterCount; ++i) {
        if (commitComponentTelemetry) {
            simd_float3 fThrust = aero_thruster_evaluate_force(&ac->thrusters[i], &atmo, mach);
            aero_body_add_force_at_local_point(evalBody, fThrust, ac->thrusters[i].localNozzlePos);
        } else {
            AeroThruster tempThr = ac->thrusters[i];
            simd_float3 fThrust  = aero_thruster_evaluate_force(&tempThr, &atmo, mach);
            aero_body_add_force_at_local_point(evalBody, fThrust, tempThr.localNozzlePos);
        }
    }

    // 3. Tricycle landing gear ground contact
    for (uint32_t i = 0; i < ac->gearCount; ++i) {
        if (commitComponentTelemetry) {
            aero_gear_evaluate_and_apply(
                &ac->gears[i],
                evalBody,
                ac->gearDeployRatio,
                yawPedal,
                wheelBrake,
                dt,
                groundFn,
                groundContext
            );
        } else {
            AeroLandingGear tempGear = ac->gears[i];
            aero_gear_evaluate_and_apply(
                &tempGear,
                evalBody,
                ac->gearDeployRatio,
                yawPedal,
                wheelBrake,
                dt,
                groundFn,
                groundContext
            );
        }
    }
}

static AeroRK4Derivative aero_aircraft_compute_rk4_deriv(
    AeroAircraftModel *ac,
    const AeroRigidBody *stateBody,
    float yawPedal,
    float wheelBrake,
    float dt,
    AeroGroundQueryFn groundFn,
    void *groundContext
) {
    AeroRigidBody workBody = *stateBody;
    aero_aircraft_accumulate_forces_on_body(
        ac,
        &workBody,
        yawPedal,
        wheelBrake,
        dt,
        groundFn,
        groundContext,
        false
    );

    AeroRK4Derivative deriv;
    deriv.dPosWorld = workBody.velocityWorld;

    simd_float3 accelWorld = workBody.accumulatedForceWorld / workBody.massKg;
    accelWorld.y -= AERO_STANDARD_GRAVITY;
    deriv.dVelWorld = accelWorld;

    simd_float3 omega = workBody.angularVelocityBody;
    simd_quatf omegaQ = simd_quaternion(omega.x, omega.y, omega.z, 0.0f);
    simd_quatf dq     = simd_mul(workBody.orientation, omegaQ);
    deriv.dQuatVec    = 0.5f * dq.vector;

    simd_float3 Iw   = workBody.inertiaBody * omega;
    simd_float3 gyro = simd_cross(omega, Iw);
    deriv.dOmegaBody = (workBody.accumulatedTorqueBody - gyro) * workBody.invInertiaBody;
    return deriv;
}

static void aero_aircraft_refresh_telemetry_and_rig(
    AeroAircraftModel *ac,
    AeroGroundQueryFn groundFn,
    void *groundContext
) {
    AeroAtmosphereState atmo = aero_atmosphere_isa(ac->body.positionWorld.y, ac->ambientWindWorld);
    simd_float3 vAirWorld    = ac->body.velocityWorld - ac->ambientWindWorld;
    simd_float3 vAirBody     = simd_act(simd_conjugate(ac->body.orientation), vAirWorld);
    float tas                = simd_length(vAirBody);
    float mach               = (atmo.speedOfSoundMps > 1.0f) ? (tas / atmo.speedOfSoundMps) : 0.0f;

    float easMps   = tas * sqrtf(fmaxf(0.0f, atmo.densityKgM3 / 1.2250f));
    float iasKnots = easMps * 1.94384449f;

    float alphaRad = 0.0f;
    float betaRad  = 0.0f;
    if (tas > 0.5f) {
        float uFwd = -vAirBody.z;
        alphaRad   = atan2f(-vAirBody.y, uFwd);
        betaRad    = asinf(aero_ac_clampf(vAirBody.x / tas, -1.0f, 1.0f));
    }

    float gLoadNormal = ac->body.lastNonGravForceBody.y / (ac->body.massKg * AERO_STANDARD_GRAVITY);

    float groundY = 0.0f;
    simd_float3 groundNormal = simd_make_float3(0.0f, 1.0f, 0.0f);
    if (groundFn != NULL) {
        groundFn(
            ac->body.positionWorld.x,
            ac->body.positionWorld.z,
            groundContext,
            &groundY,
            &groundNormal
        );
    }

    simd_quatf q          = ac->body.orientation;
    simd_float3 fwdWorld   = simd_act(q, simd_make_float3(0.0f, 0.0f, -1.0f));
    simd_float3 upWorld    = simd_act(q, simd_make_float3(0.0f, 1.0f,  0.0f));
    simd_float3 rightWorld = simd_act(q, simd_make_float3(1.0f, 0.0f,  0.0f));

    const float RAD2DEG = 180.0f / (float)M_PI;
    float pitchDeg   = asinf(aero_ac_clampf(fwdWorld.y, -1.0f, 1.0f)) * RAD2DEG;
    float rollDeg    = atan2f(-rightWorld.y, upWorld.y) * RAD2DEG;
    float headingDeg = atan2f(fwdWorld.x, -fwdWorld.z) * RAD2DEG;
    if (headingDeg < 0.0f) {
        headingDeg += 360.0f;
    }

    simd_float3 totalAeroBody = simd_make_float3(0.0f, 0.0f, 0.0f);
    for (uint32_t i = 0; i < ac->surfaceCount; ++i) {
        totalAeroBody += ac->surfaces[i].lastTotalForceBody;
    }

    float totalLiftN = 0.0f;
    float totalDragN = 0.0f;
    if (tas > 0.2f) {
        simd_float3 dragDirBody = -vAirBody / tas;
        totalDragN = fmaxf(0.0f, simd_dot(totalAeroBody, dragDirBody));

        simd_float3 liftRaw = simd_cross(simd_make_float3(1.0f, 0.0f, 0.0f), vAirBody);
        float liftRawLen    = simd_length(liftRaw);
        if (liftRawLen > 1e-5f) {
            totalLiftN = simd_dot(totalAeroBody, liftRaw / liftRawLen);
        }
    }

    float totalThrustN = 0.0f;
    float abSum        = 0.0f;
    for (uint32_t i = 0; i < ac->thrusterCount; ++i) {
        totalThrustN += ac->thrusters[i].currentThrustN;
        abSum        += ac->thrusters[i].afterburnerRatio;
    }
    float avgAB = (ac->thrusterCount > 0) ? (abSum / (float)ac->thrusterCount) : 0.0f;

    bool wow = false;
    if (ac->gearDeployRatio > 0.5f) {
        for (uint32_t i = 0; i < ac->gearCount; ++i) {
            if (ac->gears[i].onGround) {
                wow = true;
                break;
            }
        }
    }

    ac->telemetry.trueAirspeedMps        = tas;
    ac->telemetry.indicatedAirspeedKnots = iasKnots;
    ac->telemetry.machNumber             = mach;
    ac->telemetry.alphaRad               = alphaRad;
    ac->telemetry.betaRad                = betaRad;
    ac->telemetry.gLoadNormal            = gLoadNormal;
    ac->telemetry.altitudeMSL            = ac->body.positionWorld.y;
    ac->telemetry.altitudeAGL            = fmaxf(0.0f, ac->body.positionWorld.y - groundY);
    ac->telemetry.pitchDeg               = pitchDeg;
    ac->telemetry.rollDeg                = rollDeg;
    ac->telemetry.headingDeg             = headingDeg;
    ac->telemetry.totalThrustN           = totalThrustN;
    ac->telemetry.totalDragN             = totalDragN;
    ac->telemetry.totalLiftN             = totalLiftN;
    ac->telemetry.afterburnerRatio       = avgAB;
    ac->telemetry.isSupercruising        = (mach > 1.02f) && (avgAB <= 1e-3f) && !wow;
    ac->telemetry.weightOnWheels         = wow;

    // Export visual articulation rig
    ac->visualRig.leftFlaperonRad     = (ac->surfaceCount > 0) ? ac->surfaces[0].currentDeflectionRad : 0.0f;
    ac->visualRig.rightFlaperonRad    = (ac->surfaceCount > 1) ? ac->surfaces[1].currentDeflectionRad : 0.0f;
    ac->visualRig.leftStabilatorRad   = (ac->surfaceCount > 2) ? ac->surfaces[2].currentDeflectionRad : 0.0f;
    ac->visualRig.rightStabilatorRad  = (ac->surfaceCount > 3) ? ac->surfaces[3].currentDeflectionRad : 0.0f;
    ac->visualRig.leftRudderRad       = (ac->surfaceCount > 4) ? ac->surfaces[4].currentDeflectionRad : 0.0f;
    ac->visualRig.rightRudderRad      = (ac->surfaceCount > 5) ? ac->surfaces[5].currentDeflectionRad : 0.0f;
    ac->visualRig.leftNozzlePitchRad  = (ac->thrusterCount > 0) ? ac->thrusters[0].nozzlePitchRad : 0.0f;
    ac->visualRig.rightNozzlePitchRad = (ac->thrusterCount > 1) ? ac->thrusters[1].nozzlePitchRad : 0.0f;
    ac->visualRig.gearDeployRatio     = ac->gearDeployRatio;
}

AeroAircraftModel *aero_aircraft_create_f22(float initialAltitudeMSL, float initialMach) {
    size_t rawSize     = sizeof(AeroAircraftModel);
    size_t alignedSize = ((rawSize + 63u) / 64u) * 64u;
    AeroAircraftModel *ac = (AeroAircraftModel *)aligned_alloc(64u, alignedSize);
    if (!ac) {
        return NULL;
    }
    aero_aircraft_init_f22(ac, initialAltitudeMSL, initialMach);
    return ac;
}

void aero_aircraft_destroy(AeroAircraftModel *ac) {
    if (ac) {
        free(ac);
    }
}

static AeroSurfaceElement aero_make_surface(
    AeroSurfaceRole role,
    simd_float3 pos,
    simd_float3 liftNormal,
    float areaM2,
    float aspectRatio,
    float oswaldEff,
    AeroAirfoilProfile profile,
    float pitchMix,
    float rollMix,
    float yawMix,
    float brakeCd
) {
    AeroSurfaceElement s;
    memset(&s, 0, sizeof(s));
    s.role             = role;
    s.localPosition    = pos;
    s.chordForwardBody = simd_make_float3(0.0f, 0.0f, -1.0f);
    s.liftNormalBody   = simd_normalize(liftNormal);
    s.areaM2           = areaM2;
    s.aspectRatio      = aspectRatio;
    s.oswaldEfficiency = oswaldEff;
    s.profile          = profile;
    s.pitchMixRad      = pitchMix;
    s.rollMixRad       = rollMix;
    s.yawMixRad        = yawMix;
    s.brakeDragCd      = brakeCd;
    return s;
}

void aero_aircraft_init_f22(AeroAircraftModel *ac, float initialAltitudeMSL, float initialMach) {
    if (!ac) {
        return;
    }
    memset(ac, 0, sizeof(*ac));

    ac->integrator       = AeroIntegratorRK4;
    ac->ambientWindWorld = simd_make_float3(0.0f, 0.0f, 0.0f);

    // Digital FBW Stability Augmentation & +9G / -3G Envelope Protection
    ac->sas.enabled            = true;
    ac->sas.maxPositiveG       = 9.0f;
    ac->sas.maxNegativeG       = -3.0f;
    ac->sas.maxAlphaProtectRad = 0.7854f; // ~45 deg
    ac->sas.pitchRateGain      = 0.45f;
    ac->sas.rollRateGain       = 0.25f;
    ac->sas.yawDampingGain     = 0.65f;

    // F-22A combat-loaded mass & principal moments of inertia (kg, kg*m^2)
    aero_body_init(
        &ac->body,
        24200.0f,
        simd_make_float3(165000.0f, 215000.0f, 62000.0f),
        simd_make_float3(0.0f, initialAltitudeMSL, 0.0f),
        simd_make_float3(0.0f, 0.0f, 0.0f),
        simd_quaternion(0.0f, 0.0f, 0.0f, 1.0f)
    );

    // ------------------------------------------------------------------------
    // 8 Physical Aerodynamic Surface Panels
    // ------------------------------------------------------------------------
    ac->surfaceCount = 8;

    AeroAirfoilProfile wingProf = {
        .clSlopePerRad        = 3.85f,
        .clZeroAlpha          = 0.038f,
        .clMax                = 1.45f,
        .stallAlphaRad        = 0.40f,
        .cd0Subsonic          = 0.0085f,
        .transonicWaveDrag    = 0.0120f,
        .controlEffectiveness = 0.55f
    };
    ac->surfaces[0] = aero_make_surface(
        AeroSurfaceRoleLeftWing,
        simd_make_float3(-3.50f, 0.05f, 0.35f),
        simd_make_float3(0.0f, 1.0f, 0.0f),
        39.0f, 2.36f, 0.82f, wingProf,
        0.0f, +0.32f, 0.0f, 0.035f
    );
    ac->surfaces[1] = aero_make_surface(
        AeroSurfaceRoleRightWing,
        simd_make_float3(+3.50f, 0.05f, 0.35f),
        simd_make_float3(0.0f, 1.0f, 0.0f),
        39.0f, 2.36f, 0.82f, wingProf,
        0.0f, -0.32f, 0.0f, 0.035f
    );

    AeroAirfoilProfile stabProf = {
        .clSlopePerRad        = 2.20f,
        .clZeroAlpha          = -0.015f,
        .clMax                = 1.45f,
        .stallAlphaRad        = 0.62f,
        .cd0Subsonic          = 0.0090f,
        .transonicWaveDrag    = 0.0110f,
        .controlEffectiveness = 1.45f
    };
    ac->surfaces[2] = aero_make_surface(
        AeroSurfaceRoleLeftStabilator,
        simd_make_float3(-2.40f, 0.06f, 6.80f),
        simd_make_float3(0.0f, 1.0f, 0.0f),
        6.4f, 2.20f, 0.80f, stabProf,
        -0.42f, +0.14f, 0.0f, 0.020f
    );
    ac->surfaces[3] = aero_make_surface(
        AeroSurfaceRoleRightStabilator,
        simd_make_float3(+2.40f, 0.06f, 6.80f),
        simd_make_float3(0.0f, 1.0f, 0.0f),
        6.4f, 2.20f, 0.80f, stabProf,
        -0.42f, -0.14f, 0.0f, 0.020f
    );

    // 28-deg outward-canted twin vertical tails:
    // At beta=0, alpha>0: equal +Y pitch-stabilizing lift and cancelling +-X lateral forces.
    // At yawPedal=+1: both rudders push tail left (-X), generating tau.y < 0 (nose yaws right).
    const float cantRad = 28.0f * ((float)M_PI / 180.0f);
    const float c28     = cosf(cantRad);
    const float s28     = sinf(cantRad);
    AeroAirfoilProfile vtailProf = {
        .clSlopePerRad        = 2.80f,
        .clZeroAlpha          = 0.0f,
        .clMax                = 1.30f,
        .stallAlphaRad        = 0.42f,
        .cd0Subsonic          = 0.0090f,
        .transonicWaveDrag    = 0.0110f,
        .controlEffectiveness = 0.65f
    };
    ac->surfaces[4] = aero_make_surface(
        AeroSurfaceRoleLeftVerticalTail,
        simd_make_float3(-1.85f, 1.55f, 6.35f),
        simd_make_float3(-c28, -s28, 0.0f),
        8.3f, 1.85f, 0.78f, vtailProf,
        0.0f, 0.0f, +0.35f, 0.045f
    );
    ac->surfaces[5] = aero_make_surface(
        AeroSurfaceRoleRightVerticalTail,
        simd_make_float3(+1.85f, 1.55f, 6.35f),
        simd_make_float3(-c28, +s28, 0.0f),
        8.3f, 1.85f, 0.78f, vtailProf,
        0.0f, 0.0f, +0.35f, 0.045f
    );

    // Chined forebody / blended fuselage lifting body ahead of CG
    AeroAirfoilProfile fuseLiftProf = {
        .clSlopePerRad        = 3.20f,
        .clZeroAlpha          = 0.055f,
        .clMax                = 1.35f,
        .stallAlphaRad        = 0.48f,
        .cd0Subsonic          = 0.0055f,
        .transonicWaveDrag    = 0.0070f,
        .controlEffectiveness = 0.0f
    };
    ac->surfaces[6] = aero_make_surface(
        AeroSurfaceRoleFuselageLiftBody,
        simd_make_float3(0.0f, 0.0f, -0.45f),
        simd_make_float3(0.0f, 1.0f, 0.0f),
        30.0f, 1.45f, 0.72f, fuseLiftProf,
        0.0f, 0.0f, 0.0f, 0.045f
    );

    // Fuselage lateral side body
    AeroAirfoilProfile fuseSideProf = {
        .clSlopePerRad        = 1.25f,
        .clZeroAlpha          = 0.0f,
        .clMax                = 0.95f,
        .stallAlphaRad        = 0.45f,
        .cd0Subsonic          = 0.0080f,
        .transonicWaveDrag    = 0.0090f,
        .controlEffectiveness = 0.0f
    };
    ac->surfaces[7] = aero_make_surface(
        AeroSurfaceRoleFuselageSideBody,
        simd_make_float3(0.0f, 0.10f, -0.20f),
        simd_make_float3(1.0f, 0.0f, 0.0f),
        14.0f, 0.85f, 0.65f, fuseSideProf,
        0.0f, 0.0f, 0.0f, 0.0f
    );

    // ------------------------------------------------------------------------
    // 2 Twin Pratt & Whitney F119-PW-100 Turbofans with +-20 deg 2D Pitch TVC
    // ------------------------------------------------------------------------
    ac->thrusterCount = 2;
    const float maxTvcRad = 20.0f * ((float)M_PI / 180.0f);
    for (uint32_t i = 0; i < 2; ++i) {
        float xPos = (i == 0) ? -0.72f : +0.72f;
        ac->thrusters[i].localNozzlePos       = simd_make_float3(xPos, 0.0f, 8.55f);
        ac->thrusters[i].nominalThrustDirBody = simd_make_float3(0.0f, 0.0f, -1.0f);
        ac->thrusters[i].maxDryThrustSL_N     = 116000.0f;
        ac->thrusters[i].maxAfterburnerSL_N   = 40000.0f;
        ac->thrusters[i].spoolRatePerSec      = 1.8f;
        ac->thrusters[i].maxPitchVectorRad    = maxTvcRad;
        ac->thrusters[i].maxYawVectorRad      = 0.0f;
    }

    // ------------------------------------------------------------------------
    // 3-Point Tricycle Landing Gear
    // ------------------------------------------------------------------------
    ac->gearCount = 3;
    // Nose gear
    ac->gears[0].localMountPos      = simd_make_float3(0.0f, -0.65f, -5.20f);
    ac->gears[0].strutLengthM       = 1.45f;
    ac->gears[0].springStiffnessNpm = 240000.0f;
    ac->gears[0].damperNsPm         = 52000.0f;
    ac->gears[0].rollingFriction    = 0.018f;
    ac->gears[0].brakeFriction      = 0.35f;
    ac->gears[0].lateralGrip        = 0.85f;
    ac->gears[0].maxSteerRad        = 0.52f;

    // Left & Right Main gears
    for (uint32_t i = 1; i <= 2; ++i) {
        float xPos = (i == 1) ? -1.95f : +1.95f;
        ac->gears[i].localMountPos      = simd_make_float3(xPos, -0.60f, 0.95f);
        ac->gears[i].strutLengthM       = 1.40f;
        ac->gears[i].springStiffnessNpm = 560000.0f;
        ac->gears[i].damperNsPm         = 130000.0f;
        ac->gears[i].rollingFriction    = 0.018f;
        ac->gears[i].brakeFriction      = 0.68f;
        ac->gears[i].lateralGrip        = 0.88f;
        ac->gears[i].maxSteerRad        = 0.0f;
    }

    bool startOnRunway = (initialAltitudeMSL <= 2.5f && initialMach < 0.05f);
    simd_float3 startPos = simd_make_float3(0.0f, initialAltitudeMSL, 0.0f);
    aero_aircraft_reset_flight(ac, startPos, 0.0f, initialMach, startOnRunway);
}

void aero_aircraft_reset_flight(
    AeroAircraftModel *ac,
    simd_float3 posWorld,
    float headingDeg,
    float machNumber,
    bool onRunway
) {
    if (!ac) {
        return;
    }

    simd_float3 spawnPos = posWorld;
    if (onRunway && spawnPos.y < 1.50f) {
        spawnPos.y += 1.84f;
    }

    float headingRad = headingDeg * ((float)M_PI / 180.0f);
    simd_quatf qHeading = simd_quaternion(-headingRad, simd_make_float3(0.0f, 1.0f, 0.0f));
    qHeading = aero_ac_normalize_quat(qHeading);

    AeroAtmosphereState atmo = aero_atmosphere_isa(spawnPos.y, ac->ambientWindWorld);
    float speed = fmaxf(0.0f, machNumber) * atmo.speedOfSoundMps;
    simd_float3 fwdWorld = simd_act(qHeading, simd_make_float3(0.0f, 0.0f, -1.0f));

    ac->body.positionWorld       = spawnPos;
    ac->body.velocityWorld       = fwdWorld * speed;
    ac->body.orientation         = qHeading;
    ac->body.angularVelocityBody = simd_make_float3(0.0f, 0.0f, 0.0f);
    aero_body_clear_forces(&ac->body);

    ac->gearDeployRatio  = onRunway ? 1.0f : 0.0f;
    ac->actuatedPitch    = 0.0f;
    ac->actuatedRoll     = 0.0f;
    ac->actuatedYaw      = 0.0f;
    ac->actuatedAirbrake = 0.0f;

    for (uint32_t i = 0; i < ac->surfaceCount; ++i) {
        ac->surfaces[i].currentDeflectionRad = 0.0f;
    }

    float initialSpool = onRunway ? ((machNumber > 0.05f) ? 0.50f : 0.0f)
                                  : ((machNumber >= 1.0f) ? 1.0f : 0.70f);
    for (uint32_t i = 0; i < ac->thrusterCount; ++i) {
        ac->thrusters[i].currentSpool     = initialSpool;
        ac->thrusters[i].afterburnerRatio = 0.0f;
        ac->thrusters[i].nozzlePitchRad   = 0.0f;
        ac->thrusters[i].nozzleYawRad     = 0.0f;
    }

    for (uint32_t i = 0; i < ac->gearCount; ++i) {
        ac->gears[i].onGround              = false;
        ac->gears[i].compressionM          = 0.0f;
        ac->gears[i].lastContactForceWorld = simd_make_float3(0.0f, 0.0f, 0.0f);
    }

    aero_aircraft_accumulate_forces_on_body(
        ac,
        &ac->body,
        0.0f,
        onRunway ? 0.5f : 0.0f,
        AERO_DEFAULT_DT,
        NULL,
        NULL,
        true
    );
    aero_aircraft_refresh_telemetry_and_rig(ac, NULL, NULL);
}

void aero_aircraft_step(
    AeroAircraftModel *ac,
    const AeroControlInputs *inputs,
    float dt,
    AeroGroundQueryFn groundFn,
    void *groundContext
) {
    if (!ac || !inputs || !isfinite(dt) || dt <= 0.0f) {
        return;
    }

    float stepDt = fminf(dt, 0.1f);

    float pilotPitch    = aero_ac_clampf(inputs->pitchStick, -1.0f, 1.0f);
    float pilotRoll     = aero_ac_clampf(inputs->rollStick,  -1.0f, 1.0f);
    float pilotYaw      = aero_ac_clampf(inputs->yawPedal,   -1.0f, 1.0f);
    float pilotThrottle = aero_ac_clampf(inputs->throttle,    0.0f, 1.0f);
    float pilotAirbrake = aero_ac_clampf(inputs->airbrake,    0.0f, 1.0f);
    float pilotBrake    = aero_ac_clampf(inputs->wheelBrake,  0.0f, 1.0f);

    // 1. Flight Control System (Digital FBW SAS + Closed-Loop G-Limiter vs Direct Stick)
    float cmdPitch = pilotPitch;
    float cmdRoll  = pilotRoll;
    float cmdYaw   = pilotYaw;

    if (ac->sas.enabled) {
        simd_float3 omega = ac->body.angularVelocityBody;
        float tas         = ac->telemetry.trueAirspeedMps;
        float currentG    = ac->telemetry.gLoadNormal;
        float alphaRad    = ac->telemetry.alphaRad;
        bool wow          = ac->telemetry.weightOnWheels;

        AeroAtmosphereState atmoNow = aero_atmosphere_isa(ac->body.positionWorld.y, ac->ambientWindWorld);
        float qDyn = 0.5f * atmoNow.densityKgM3 * tas * tas;

        // Roll & Yaw stability augmentation:
        // Note: +rollStick -> omega.z < 0 (right roll), +yawPedal -> omega.y < 0 (right yaw)
        cmdRoll = pilotRoll + ac->sas.rollRateGain * omega.z;
        cmdYaw  = pilotYaw  + ac->sas.yawDampingGain * omega.y - 0.35f * ac->telemetry.betaRad;

        if (wow && tas < 35.0f) {
            // Static / taxi ground check: direct deflection with rate damping
            cmdPitch = pilotPitch - ac->sas.pitchRateGain * omega.x;
        } else if (wow) {
            // Smooth controlled takeoff rotation rate command
            float qCmd = pilotPitch * 0.32f;
            cmdPitch   = 1.8f * (qCmd - omega.x);
        } else {
            simd_float3 upBody = simd_act(
                simd_conjugate(ac->body.orientation),
                simd_make_float3(0.0f, 1.0f, 0.0f)
            );

            float qCmd   = 0.0f;
            float ffTrim = 0.0f;
            if (fabsf(pilotPitch) <= 0.02f && tas > 60.0f) {
                // Hands-off 1G level flight-path hold & pitch-rate damping
                float climbRate = ac->body.velocityWorld.y;
                qCmd = 0.10f * aero_ac_clampf(upBody.y - currentG, -0.8f, 0.8f)
                     - 0.0025f * aero_ac_clampf(climbRate, -40.0f, 40.0f);
                ffTrim = 0.0f;
            } else {
                qCmd   = pilotPitch * 0.90f;
                ffTrim = (tas > 55.0f) ? (2.15f * alphaRad) : 0.0f;
            }

            if (tas > 45.0f) {
                float maxPosG = fmaxf(ac->sas.maxPositiveG, 2.0f);
                float maxNegG = fminf(ac->sas.maxNegativeG, -1.0f);
                float weightN = ac->body.massKg * AERO_STANDARD_GRAVITY;

                // Critical wing-body AoA corresponding to structural G limits at current dynamic pressure
                float maxAlphaLim = (ac->sas.maxAlphaProtectRad > 0.1f) ? ac->sas.maxAlphaProtectRad : 0.7854f;
                float alphaMaxG = ((maxPosG * weightN) / fmaxf(qDyn, 500.0f) - 4.10f) / 394.0f;
                float alphaMinG = ((maxNegG * weightN) / fmaxf(qDyn, 500.0f) - 4.10f) / 394.0f;
                alphaMaxG = aero_ac_clampf(alphaMaxG, 0.025f, maxAlphaLim);
                alphaMinG = aero_ac_clampf(alphaMinG, -0.42f, -0.020f);

                float qSteadyMax = ((maxPosG - upBody.y) * AERO_STANDARD_GRAVITY) / tas;
                float qSteadyMin = ((maxNegG - upBody.y) * AERO_STANDARD_GRAVITY) / tas;

                float qUpper = qSteadyMax + 3.0f * (alphaMaxG - alphaRad);
                float qLower = qSteadyMin + 3.0f * (alphaMinG - alphaRad);

                if (currentG > maxPosG) {
                    qUpper -= 0.25f * (currentG - maxPosG);
                } else if (currentG < maxNegG) {
                    qLower -= 0.25f * (currentG - maxNegG);
                }

                qCmd = aero_ac_clampf(qCmd, qLower, qUpper);
            }

            // Dynamic-pressure scheduled pitch-rate tracking + static stability feedforward
            float gainScale = aero_ac_clampf(24000.0f / fmaxf(qDyn, 3000.0f), 0.70f, 3.20f);
            cmdPitch = ffTrim + (3.6f * ac->sas.pitchRateGain) * gainScale * (qCmd - omega.x);
        }
    }

    cmdPitch = aero_ac_clampf(cmdPitch, -1.0f, 1.0f);
    cmdRoll  = aero_ac_clampf(cmdRoll,  -1.0f, 1.0f);
    cmdYaw   = aero_ac_clampf(cmdYaw,   -1.0f, 1.0f);

    // 2. Hydraulic / electro-hydrostatic actuator servo dynamics
    float servoAlpha     = fminf(1.0f, 20.0f * stepDt);
    ac->actuatedPitch    += (cmdPitch - ac->actuatedPitch) * servoAlpha;
    ac->actuatedRoll     += (cmdRoll  - ac->actuatedRoll)  * servoAlpha;
    ac->actuatedYaw      += (cmdYaw   - ac->actuatedYaw)   * servoAlpha;
    ac->actuatedAirbrake += (pilotAirbrake - ac->actuatedAirbrake) * fminf(1.0f, 4.0f * stepDt);

    float gearTarget = inputs->gearDown ? 1.0f : 0.0f;
    float gearStep   = 0.65f * stepDt;
    if (ac->gearDeployRatio < gearTarget) {
        ac->gearDeployRatio = fminf(gearTarget, ac->gearDeployRatio + gearStep);
    } else if (ac->gearDeployRatio > gearTarget) {
        ac->gearDeployRatio = fmaxf(gearTarget, ac->gearDeployRatio - gearStep);
    }

    // 3. Apply control mixing to surface panels & FADEC/2D-TVC thrusters
    for (uint32_t i = 0; i < ac->surfaceCount; ++i) {
        AeroSurfaceElement *s = &ac->surfaces[i];
        s->currentDeflectionRad =
            s->pitchMixRad * ac->actuatedPitch +
            s->rollMixRad  * ac->actuatedRoll  +
            s->yawMixRad   * ac->actuatedYaw;
    }

    for (uint32_t i = 0; i < ac->thrusterCount; ++i) {
        aero_thruster_update_fadec(
            &ac->thrusters[i],
            pilotThrottle,
            ac->actuatedPitch,
            ac->actuatedYaw,
            stepDt
        );
    }

    // 4. Advance 6-DoF rigid-body dynamics (Symplectic Euler or 4th-Order Runge-Kutta)
    if (ac->integrator == AeroIntegratorSymplecticEuler) {
        aero_aircraft_accumulate_forces_on_body(
            ac,
            &ac->body,
            pilotYaw,
            pilotBrake,
            stepDt,
            groundFn,
            groundContext,
            true
        );
        aero_body_integrate_symplectic_euler(&ac->body, stepDt, true);
    } else {
        const AeroRigidBody y0 = ac->body;

        AeroRK4Derivative k1 = aero_aircraft_compute_rk4_deriv(
            ac, &y0, pilotYaw, pilotBrake, stepDt, groundFn, groundContext
        );

        AeroRigidBody y2 = y0;
        y2.positionWorld       = y0.positionWorld + (0.5f * stepDt) * k1.dPosWorld;
        y2.velocityWorld       = y0.velocityWorld + (0.5f * stepDt) * k1.dVelWorld;
        y2.orientation.vector  = y0.orientation.vector + (0.5f * stepDt) * k1.dQuatVec;
        y2.orientation         = aero_ac_normalize_quat(y2.orientation);
        y2.angularVelocityBody = y0.angularVelocityBody + (0.5f * stepDt) * k1.dOmegaBody;

        AeroRK4Derivative k2 = aero_aircraft_compute_rk4_deriv(
            ac, &y2, pilotYaw, pilotBrake, stepDt, groundFn, groundContext
        );

        AeroRigidBody y3 = y0;
        y3.positionWorld       = y0.positionWorld + (0.5f * stepDt) * k2.dPosWorld;
        y3.velocityWorld       = y0.velocityWorld + (0.5f * stepDt) * k2.dVelWorld;
        y3.orientation.vector  = y0.orientation.vector + (0.5f * stepDt) * k2.dQuatVec;
        y3.orientation         = aero_ac_normalize_quat(y3.orientation);
        y3.angularVelocityBody = y0.angularVelocityBody + (0.5f * stepDt) * k2.dOmegaBody;

        AeroRK4Derivative k3 = aero_aircraft_compute_rk4_deriv(
            ac, &y3, pilotYaw, pilotBrake, stepDt, groundFn, groundContext
        );

        AeroRigidBody y4 = y0;
        y4.positionWorld       = y0.positionWorld + stepDt * k3.dPosWorld;
        y4.velocityWorld       = y0.velocityWorld + stepDt * k3.dVelWorld;
        y4.orientation.vector  = y0.orientation.vector + stepDt * k3.dQuatVec;
        y4.orientation         = aero_ac_normalize_quat(y4.orientation);
        y4.angularVelocityBody = y0.angularVelocityBody + stepDt * k3.dOmegaBody;

        AeroRK4Derivative k4 = aero_aircraft_compute_rk4_deriv(
            ac, &y4, pilotYaw, pilotBrake, stepDt, groundFn, groundContext
        );

        const float w = stepDt / 6.0f;
        ac->body.positionWorld = y0.positionWorld + w * (k1.dPosWorld + 2.0f * k2.dPosWorld + 2.0f * k3.dPosWorld + k4.dPosWorld);
        ac->body.velocityWorld = y0.velocityWorld + w * (k1.dVelWorld + 2.0f * k2.dVelWorld + 2.0f * k3.dVelWorld + k4.dVelWorld);

        simd_quatf nextQ;
        nextQ.vector = y0.orientation.vector + w * (k1.dQuatVec + 2.0f * k2.dQuatVec + 2.0f * k3.dQuatVec + k4.dQuatVec);
        ac->body.orientation = aero_ac_normalize_quat(nextQ);

        ac->body.angularVelocityBody = y0.angularVelocityBody + w * (k1.dOmegaBody + 2.0f * k2.dOmegaBody + 2.0f * k3.dOmegaBody + k4.dOmegaBody);

        // Synchronize live panel/thruster/gear force telemetry with post-RK4 state
        aero_aircraft_accumulate_forces_on_body(
            ac,
            &ac->body,
            pilotYaw,
            pilotBrake,
            stepDt,
            groundFn,
            groundContext,
            true
        );
    }

    // 5. Update exported flight telemetry and 3D visual articulation rig
    aero_aircraft_refresh_telemetry_and_rig(ac, groundFn, groundContext);
}

void aero_aircraft_wind_tunnel_eval(
    AeroAircraftModel *ac,
    float altitudeMSL,
    float machNumber,
    float alphaRad,
    float pitchCmd,
    float *outLiftN,
    float *outDragN,
    float *outPitchMomentNm
) {
    if (!ac) {
        if (outLiftN) *outLiftN = 0.0f;
        if (outDragN) *outDragN = 0.0f;
        if (outPitchMomentNm) *outPitchMomentNm = 0.0f;
        return;
    }

    AeroAtmosphereState atmo = aero_atmosphere_isa(
        altitudeMSL,
        simd_make_float3(0.0f, 0.0f, 0.0f)
    );
    float speed = fmaxf(0.0f, machNumber) * atmo.speedOfSoundMps;
    float pCmd  = aero_ac_clampf(pitchCmd, -1.0f, 1.0f);

    AeroRigidBody wtBody       = ac->body;
    wtBody.positionWorld       = simd_make_float3(0.0f, altitudeMSL, 0.0f);
    wtBody.orientation         = simd_quaternion(0.0f, 0.0f, 0.0f, 1.0f);
    wtBody.angularVelocityBody = simd_make_float3(0.0f, 0.0f, 0.0f);
    wtBody.velocityWorld       = simd_make_float3(
        0.0f,
        -speed * sinf(alphaRad),
        -speed * cosf(alphaRad)
    );

    simd_float3 totalForceBody  = simd_make_float3(0.0f, 0.0f, 0.0f);
    simd_float3 totalMomentBody = simd_make_float3(0.0f, 0.0f, 0.0f);

    for (uint32_t i = 0; i < ac->surfaceCount; ++i) {
        AeroSurfaceElement s = ac->surfaces[i];
        s.currentDeflectionRad = s.pitchMixRad * pCmd;
        simd_float3 fBody = aero_surface_evaluate_force(&s, &wtBody, &atmo, machNumber, 0.0f);
        totalForceBody  += fBody;
        totalMomentBody += simd_cross(s.localPosition - wtBody.centerOfMassBody, fBody);
    }

    float liftN = 0.0f;
    float dragN = 0.0f;
    if (speed >= 0.2f) {
        simd_float3 liftDir = simd_make_float3(0.0f,  cosf(alphaRad), -sinf(alphaRad));
        simd_float3 dragDir = simd_make_float3(0.0f,  sinf(alphaRad),  cosf(alphaRad));
        liftN = simd_dot(totalForceBody, liftDir);
        dragN = simd_dot(totalForceBody, dragDir);
    }

    if (outLiftN)         *outLiftN         = liftN;
    if (outDragN)         *outDragN         = dragN;
    if (outPitchMomentNm) *outPitchMomentNm = totalMomentBody.x;
}
