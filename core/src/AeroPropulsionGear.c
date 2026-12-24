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

void aero_thruster_update_fadec(
    AeroThruster *thruster,
    float throttleInput,
    float pitchVectorCmd,
    float yawVectorCmd,
    float dt
) {
    if (!thruster) {
        return;
    }

    float throttle = aero_pg_clampf(throttleInput, 0.0f, 1.0f);
    // 0.0 .. 0.80 = Military Dry power; > 0.805 lights Afterburner cleanly
    float targetSpool = aero_pg_clampf(throttle / 0.80f, 0.0f, 1.0f);
    float targetAB    = (throttle > 0.805f) ? aero_pg_clampf((throttle - 0.805f) / 0.195f, 0.0f, 1.0f) : 0.0f;

    if (dt > 0.0f && isfinite(dt)) {
        float rate      = fmaxf(thruster->spoolRatePerSec, 0.2f);
        float alphaDry  = fminf(1.0f, rate * dt);
        float alphaAB   = fminf(1.0f, rate * 2.5f * dt);

        thruster->currentSpool     += (targetSpool - thruster->currentSpool) * alphaDry;
        thruster->afterburnerRatio += (targetAB - thruster->afterburnerRatio) * alphaAB;
    } else {
        thruster->currentSpool     = targetSpool;
        thruster->afterburnerRatio = targetAB;
    }

    thruster->currentSpool = aero_pg_clampf(thruster->currentSpool, 0.0f, 1.0f);
    if (targetAB == 0.0f && thruster->afterburnerRatio < 1e-4f) {
        thruster->afterburnerRatio = 0.0f;
    } else {
        thruster->afterburnerRatio = aero_pg_clampf(thruster->afterburnerRatio, 0.0f, 1.0f);
    }

    float pCmd = aero_pg_clampf(pitchVectorCmd, -1.0f, 1.0f);
    float yCmd = aero_pg_clampf(yawVectorCmd, -1.0f, 1.0f);
    thruster->nozzlePitchRad = pCmd * thruster->maxPitchVectorRad;
    thruster->nozzleYawRad   = yCmd * thruster->maxYawVectorRad;
}

simd_float3 aero_thruster_evaluate_force(
    AeroThruster *thruster,
    const AeroAtmosphereState *atmo,
    float machNumber
) {
    if (!thruster || !atmo) {
        return simd_make_float3(0.0f, 0.0f, 0.0f);
    }

    const float RHO_SL = 1.2250f;
    float sigma        = fmaxf(0.05f, atmo->densityKgM3 / RHO_SL);
    float altFactor    = powf(sigma, 0.70f);

    float mClamped  = aero_pg_clampf(isfinite(machNumber) ? machNumber : 0.0f, 0.0f, 1.85f);
    float ramFactor = 1.0f + 0.18f * (mClamped * mClamped);

    float baseThrustSL = thruster->maxDryThrustSL_N * thruster->currentSpool
                       + thruster->maxAfterburnerSL_N * thruster->afterburnerRatio;
    float thrustN      = fmaxf(0.0f, baseThrustSL * altFactor * ramFactor);

    // Positive nozzlePitchRad deflects reaction force downward (-Y) at aft nozzle (+Z),
    // creating positive pitch-up torque (+Z * F_down > 0 around +X).
    float cp = cosf(thruster->nozzlePitchRad);
    float sp = sinf(thruster->nozzlePitchRad);
    float cy = cosf(thruster->nozzleYawRad);
    float sy = sinf(thruster->nozzleYawRad);

    simd_float3 dirBody   = simd_make_float3(-cp * sy, -sp, -cp * cy);
    simd_float3 forceBody = dirBody * thrustN;

    thruster->currentThrustN      = thrustN;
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
    if (penetration <= 0.0f) {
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

    // Spring-damper normal suspension force
    float vNormal = simd_dot(vContactWorld, groundNormal);
    float fNormal = gear->springStiffnessNpm * comp - gear->damperNsPm * vNormal;
    if (fNormal < 0.0f) {
        fNormal = 0.0f;
    }
    float maxNormalCap = body->massKg * AERO_STANDARD_GRAVITY * 6.0f;
    if (fNormal > maxNormalCap) {
        fNormal = maxNormalCap;
    }

    // Nosewheel steering fades gently at high groundspeed for directional stability during takeoff roll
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

    float dtSafe   = (isfinite(dt) && dt > 1e-4f) ? dt : AERO_DEFAULT_DT;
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
