#include "AeroPhysicsCore.h"
#include <math.h>

#ifndef M_PI
#define M_PI 3.14159265358979323846
#endif

static float aero_clampf(float x, float lo, float hi) {
    if (x < lo) return lo;
    if (x > hi) return hi;
    return x;
}

simd_float3 aero_surface_evaluate_force(
    AeroSurfaceElement *surface,
    const AeroRigidBody *body,
    const AeroAtmosphereState *atmo,
    float machNumber,
    float airbrakeNormalized
) {
    if (!surface || !body || !atmo) {
        return simd_make_float3(0.0f, 0.0f, 0.0f);
    }

    simd_float3 vElem = aero_body_air_velocity_at_local_point(
        body,
        surface->localPosition,
        atmo->windVelocityWorld
    );

    float V = simd_length(vElem);
    if (!isfinite(V) || V < 0.2f) {
        surface->lastLocalAlphaRad     = 0.0f;
        surface->lastDynamicPressurePa = 0.0f;
        surface->lastStallFraction     = 0.0f;
        surface->lastLiftForceBody     = simd_make_float3(0.0f, 0.0f, 0.0f);
        surface->lastDragForceBody     = simd_make_float3(0.0f, 0.0f, 0.0f);
        surface->lastTotalForceBody    = simd_make_float3(0.0f, 0.0f, 0.0f);
        return surface->lastTotalForceBody;
    }

    float qDyn = 0.5f * atmo->densityKgM3 * V * V;
    surface->lastDynamicPressurePa = qDyn;

    // Span axis perpendicular to chord-forward and lift-normal vectors
    simd_float3 spanRaw = simd_cross(surface->chordForwardBody, surface->liftNormalBody);
    float spanLen       = simd_length(spanRaw);
    simd_float3 spanAxis = (spanLen > 1e-6f)
        ? (spanRaw / spanLen)
        : simd_make_float3(1.0f, 0.0f, 0.0f);

    // Project out spanwise velocity component to obtain 2D chord-normal flow
    simd_float3 v2D = vElem - spanAxis * simd_dot(vElem, spanAxis);
    float v2DLen    = simd_length(v2D);

    float alpha = 0.0f;
    if (v2DLen >= 0.05f) {
        float uFwd  = simd_dot(v2D, surface->chordForwardBody);
        float wNorm = simd_dot(v2D, surface->liftNormalBody);
        alpha = atan2f(-wNorm, uFwd);
    }
    surface->lastLocalAlphaRad = alpha;

    // Effective AoA including control surface deflection
    float effAlpha = alpha + surface->profile.controlEffectiveness * surface->currentDeflectionRad;
    effAlpha = aero_clampf(effAlpha, -(float)M_PI, (float)M_PI);

    // Smooth pre-stall attached flow rounded near +-clMax
    float clMaxSafe = fmaxf(surface->profile.clMax, 0.05f);
    float clLinear  = surface->profile.clZeroAlpha + surface->profile.clSlopePerRad * effAlpha;
    float normLin   = clLinear / clMaxSafe;
    float normLin2  = normLin * normLin;
    float normLin6  = normLin2 * normLin2 * normLin2;
    float clPreStall = clMaxSafe * (normLin / powf(1.0f + normLin6, 1.0f / 6.0f));

    // Smooth Hermite stall transition into 3D flat-plate post-stall regime
    float stallAlpha = fmaxf(surface->profile.stallAlphaRad, 0.10f);
    float stallStart = stallAlpha * 0.90f;
    float stallWidth = fmaxf(0.08f, stallAlpha * 0.45f);
    float tStall     = aero_clampf((fabsf(effAlpha) - stallStart) / stallWidth, 0.0f, 1.0f);
    float stallFrac  = tStall * tStall * (3.0f - 2.0f * tStall);
    surface->lastStallFraction = stallFrac;

    // Post-stall flat-plate CL proportional to clMax * sin(2 * effAlpha)
    float clPostStall = 0.78f * clMaxSafe * sinf(2.0f * effAlpha);
    float cl = (1.0f - stallFrac) * clPreStall + stallFrac * clPostStall;

    // Parasitic + transonic wave + supersonic wave + airbrake + induced + post-stall pressure drag
    float M = isfinite(machNumber) ? fmaxf(0.0f, machNumber) : 0.0f;
    float dM = (M - 1.04f) / 0.14f;
    float transonicPeak = surface->profile.transonicWaveDrag * expf(-dM * dM);

    float supersonicIncrement = 0.0f;
    if (M > 0.96f) {
        float tSup = aero_clampf((M - 0.96f) / 0.26f, 0.0f, 1.0f);
        float sSup = tSup * tSup * (3.0f - 2.0f * tSup);
        float machGrowth = 0.70f + 0.42f * fmaxf(0.0f, M - 1.20f);
        supersonicIncrement = surface->profile.transonicWaveDrag * sSup * machGrowth;
    }

    float brakeNorm = aero_clampf(airbrakeNormalized, 0.0f, 1.0f);
    float cd0 = surface->profile.cd0Subsonic
              + transonicPeak
              + supersonicIncrement
              + surface->brakeDragCd * brakeNorm;

    float arSafe = fmaxf(surface->aspectRatio, 0.25f);
    float eSafe  = fmaxf(surface->oswaldEfficiency, 0.15f);
    float cdi    = (cl * cl) / ((float)M_PI * eSafe * arSafe);

    float sinAlpha = sinf(alpha);
    float cdStall  = 1.15f * sinAlpha * sinAlpha * stallFrac;
    float cd       = cd0 + cdi + cdStall;

    // Universal lift direction: normalize(spanAxis x v2D)
    simd_float3 liftForce = simd_make_float3(0.0f, 0.0f, 0.0f);
    if (v2DLen >= 0.05f) {
        simd_float3 liftRaw = simd_cross(spanAxis, v2D);
        float liftRawLen    = simd_length(liftRaw);
        if (liftRawLen > 1e-6f) {
            simd_float3 liftDir = liftRaw / liftRawLen;
            liftForce = liftDir * (qDyn * surface->areaM2 * cl);
        }
    }

    // Drag direction strictly opposes local air velocity
    simd_float3 dragDir   = -vElem / V;
    simd_float3 dragForce = dragDir * (qDyn * surface->areaM2 * cd);
    simd_float3 totalForce = liftForce + dragForce;

    surface->lastLiftForceBody  = liftForce;
    surface->lastDragForceBody  = dragForce;
    surface->lastTotalForceBody = totalForce;
    return totalForce;
}
