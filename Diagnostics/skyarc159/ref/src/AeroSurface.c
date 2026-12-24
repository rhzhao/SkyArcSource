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

simd_float3 aero_surface_evaluate_force_detailed(
    AeroSurfaceElement *surface,
    const AeroRigidBody *body,
    const AeroAtmosphereState *atmo,
    float machNumber,
    float airbrakeNormalized,
    float groundEffectDragFactor,
    float groundEffectLiftBoost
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

    float M = isfinite(machNumber) ? fmaxf(0.0f, machNumber) : 0.0f;

    // Swept-wing Prandtl-Glauert subsonic compressibility & supersonic Ackeret lift-slope scaling
    float cosSweep = cosf(aero_clampf(surface->profile.sweepAngleRad, 0.0f, 1.15f));
    float mPerp    = M * cosSweep;
    float compSlopeFactor = 1.0f;
    if (M <= 0.95f) {
        float pgBeta = sqrtf(fmaxf(0.52f, 1.0f - mPerp * mPerp));
        compSlopeFactor = 1.0f / pgBeta;
    } else if (M < 1.15f) {
        // Smooth transonic bridge from peak subsonic slope to supersonic slope
        float pgPeak = 1.0f / sqrtf(fmaxf(0.52f, 1.0f - (0.95f * cosSweep) * (0.95f * cosSweep)));
        float supRef = 1.0f / sqrtf(1.0f + 0.52f * (1.15f - 1.0f) * (1.15f - 1.0f));
        float tTrans = (M - 0.95f) / 0.20f;
        float sTrans = tTrans * tTrans * (3.0f - 2.0f * tTrans);
        compSlopeFactor = pgPeak + (supRef - pgPeak) * sTrans;
    } else {
        compSlopeFactor = 1.0f / sqrtf(1.0f + 0.52f * (M - 1.0f) * (M - 1.0f));
    }

    // Control surface effectiveness tapers mildly at high supersonic dynamic pressure / shock interaction
    float ctrlMachFactor = (M > 1.1f) ? aero_clampf(1.0f - 0.18f * (M - 1.1f), 0.58f, 1.0f) : 1.0f;
    float effAlpha = alpha + (surface->profile.controlEffectiveness * ctrlMachFactor) * surface->currentDeflectionRad;
    effAlpha = aero_clampf(effAlpha, -(float)M_PI, (float)M_PI);

    // Transonic shock-separation CL_max dip (~10% around Mach 0.98) + ground-effect lift cushion
    float dMShock   = (M - 0.98f) / 0.16f;
    float clMaxMach = 1.0f - 0.10f * expf(-dMShock * dMShock);
    float geLift    = aero_clampf(groundEffectLiftBoost, 1.0f, 1.12f);

    float clMaxSafe = fmaxf(surface->profile.clMax * clMaxMach, 0.05f);
    float effectiveSlope = surface->profile.clSlopePerRad * compSlopeFactor * geLift;
    float clLinear  = surface->profile.clZeroAlpha + effectiveSlope * effAlpha;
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

    float clPostStall = 0.78f * clMaxSafe * sinf(2.0f * effAlpha);
    float cl = (1.0f - stallFrac) * clPreStall + stallFrac * clPostStall;

    // Parasitic + Reynolds altitude viscosity correction + transonic/supersonic wave + induced + stall drag
    float dM = (M - 1.04f) / 0.14f;
    float transonicPeak = surface->profile.transonicWaveDrag * expf(-dM * dM);

    float supersonicIncrement = 0.0f;
    if (M > 0.96f) {
        float tSup = aero_clampf((M - 0.96f) / 0.26f, 0.0f, 1.0f);
        float sSup = tSup * tSup * (3.0f - 2.0f * tSup);
        float machGrowth = 0.68f + 0.40f * fmaxf(0.0f, M - 1.20f);
        supersonicIncrement = surface->profile.transonicWaveDrag * sSup * machGrowth;
    }

    // Low-density high-altitude lower Reynolds number slightly increases skin-friction boundary layer thickness
    float sigmaSafe = fmaxf(atmo->densityRatioSigma, 0.02f);
    float reynoldsSkinFactor = aero_clampf(powf(sigmaSafe, -0.06f), 0.98f, 1.22f);

    if (atmo->skySectionFlow) {
        // Mean chord from area and aspect ratio. Replace density-only
        // drag scaling by a bounded turbulent skin friction correction.
        float chord = sqrtf(surface->areaM2 / fmaxf(.25f, surface->aspectRatio));
        float re = atmo->densityKgM3 * V * chord / fmaxf(atmo->dynamicViscosityPaS, 1.e-6f);
        float ref = 1.225f * 180.f * chord / 1.7894e-5f;
        float friction = powf(log10f(fmaxf(ref, 1.e5f)) / log10f(fmaxf(re, 1.e5f)), 2.58f);
        reynoldsSkinFactor = aero_clampf(.65f + .35f * friction, .92f, 1.18f);
    }
    float brakeNorm = aero_clampf(airbrakeNormalized, 0.0f, 1.0f);
    float cd0 = surface->profile.cd0Subsonic * reynoldsSkinFactor
              + transonicPeak
              + supersonicIncrement
              + surface->brakeDragCd * brakeNorm;

    float arSafe = fmaxf(surface->aspectRatio, 0.25f);
    float eSafe  = fmaxf(surface->oswaldEfficiency, 0.15f);
    float geDrag = aero_clampf(groundEffectDragFactor, 0.35f, 1.0f);
    float cdi    = ((cl * cl) / ((float)M_PI * eSafe * arSafe)) * geDrag;

    // Section lift and induced drag use only chord-normal flow.
    // Skin friction and airbrake drag still see the entire velocity.
    float section = atmo->skySectionFlow ? aero_clampf(v2DLen*v2DLen / (V*V), 0.f, 1.f) : 1.f;
    float sinAlpha = sinf(alpha);
    float cdStall  = 1.15f * sinAlpha * sinAlpha * stallFrac;
    float cd = atmo->skySectionFlow ? cd0 + section * (cdi + cdStall)
                                     : cd0 + cdi + cdStall;

    // Universal lift direction: normalize(spanAxis x v2D)
    simd_float3 liftForce = simd_make_float3(0.0f, 0.0f, 0.0f);
    if (v2DLen >= 0.05f) {
        simd_float3 liftRaw = simd_cross(spanAxis, v2D);
        float liftRawLen    = simd_length(liftRaw);
        if (liftRawLen > 1e-6f) {
            simd_float3 liftDir = liftRaw / liftRawLen;
            liftForce = liftDir * (qDyn * surface->areaM2 * cl * section);
        }
    }

    simd_float3 dragDir    = -vElem / V;
    simd_float3 dragForce  = dragDir * (qDyn * surface->areaM2 * cd);
    simd_float3 totalForce = liftForce + dragForce;

    surface->lastLiftForceBody  = liftForce;
    surface->lastDragForceBody  = dragForce;
    surface->lastTotalForceBody = totalForce;
    return totalForce;
}

simd_float3 aero_surface_evaluate_force(
    AeroSurfaceElement *surface,
    const AeroRigidBody *body,
    const AeroAtmosphereState *atmo,
    float machNumber,
    float airbrakeNormalized
) {
    return aero_surface_evaluate_force_detailed(
        surface,
        body,
        atmo,
        machNumber,
        airbrakeNormalized,
        1.0f,
        1.0f
    );
}
