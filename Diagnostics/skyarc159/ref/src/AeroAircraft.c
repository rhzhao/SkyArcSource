#include "AeroPhysicsCore.h"
#include "airmass.h"
#include <math.h>
#include <stdlib.h>
#include <string.h>

#ifndef M_PI
#define M_PI 3.14159265358979323846
#endif

#define F22_REFERENCE_WINGSPAN_M 13.56f

// Internal helpers implemented in AeroPropulsionGear.c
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

// Wieselsberger / Torenbeek Wing-in-Ground-Effect (WIGE) factors as function of AGL height
static void aero_compute_ground_effect(
    float altitudeAGL,
    float wingSpanM,
    float *outInducedDragFactor,
    float *outLiftSlopeBoost
) {
    float h = fmaxf(0.5f, altitudeAGL);
    float b = fmaxf(1.0f, wingSpanM);
    float hb = h / b;
    if (hb >= 1.25f) {
        if (outInducedDragFactor) *outInducedDragFactor = 1.0f;
        if (outLiftSlopeBoost)    *outLiftSlopeBoost    = 1.0f;
        return;
    }
    float k = 16.0f * hb;
    float k2 = k * k;
    float phiDrag = aero_ac_clampf(k2 / (1.0f + k2), 0.42f, 1.0f);
    float cushion = 1.0f + 0.085f * expf(-3.2f * hb);
    if (outInducedDragFactor) *outInducedDragFactor = phiDrag;
    if (outLiftSlopeBoost)    *outLiftSlopeBoost    = cushion;
}

// Recompute total mass, 3D Center of Gravity, and Principal Inertia Tensor via Parallel-Axis Theorem
void aero_aircraft_recompute_mass_properties(AeroAircraftModel *ac) {
    if (!ac) {
        return;
    }

    AeroMassAndFuelSystem *mf = &ac->massFuel;
    float emptyM   = fmaxf(mf->emptyMassKg, 100.0f);
    float payloadM = fmaxf(mf->payloadMassKg, 0.0f);

    float fuelSum = 0.0f;
    float capSum  = 0.0f;
    simd_float3 weightedPos = emptyM * mf->emptyCGBody + payloadM * mf->payloadPosBody;

    uint32_t nTanks = (mf->tankCount <= AERO_MAX_FUEL_TANKS) ? mf->tankCount : AERO_MAX_FUEL_TANKS;
    for (uint32_t i = 0; i < nTanks; ++i) {
        AeroFuelTank *tk = &mf->tanks[i];
        tk->currentFuelKg = aero_ac_clampf(tk->currentFuelKg, 0.0f, fmaxf(tk->capacityKg, 0.0f));
        fuelSum += tk->currentFuelKg;
        capSum  += fmaxf(tk->capacityKg, 0.0f);
        weightedPos += tk->currentFuelKg * tk->localCentroidBody;
    }

    mf->totalFuelKg       = fuelSum;
    mf->maxFuelCapacityKg = capSum;

    float totalMass = emptyM + payloadM + fuelSum;
    simd_float3 cg  = weightedPos / totalMass;

    // Parallel-axis shift for empty airframe from emptyCGBody to instantaneous composite CG
    simd_float3 dEmpty = mf->emptyCGBody - cg;
    float ixx = mf->emptyInertiaBody.x + emptyM * (dEmpty.y * dEmpty.y + dEmpty.z * dEmpty.z);
    float iyy = mf->emptyInertiaBody.y + emptyM * (dEmpty.x * dEmpty.x + dEmpty.z * dEmpty.z);
    float izz = mf->emptyInertiaBody.z + emptyM * (dEmpty.x * dEmpty.x + dEmpty.y * dEmpty.y);

    // Payload lumped-mass parallel-axis contribution
    if (payloadM > 0.0f) {
        simd_float3 dPay = mf->payloadPosBody - cg;
        ixx += payloadM * (dPay.y * dPay.y + dPay.z * dPay.z);
        iyy += payloadM * (dPay.x * dPay.x + dPay.z * dPay.z);
        izz += payloadM * (dPay.x * dPay.x + dPay.y * dPay.y);
    }

    // Each fuel tank's local cuboid self-inertia + parallel-axis theorem contribution
    for (uint32_t i = 0; i < nTanks; ++i) {
        const AeroFuelTank *tk = &mf->tanks[i];
        float m = tk->currentFuelKg;
        if (m <= 0.01f) continue;

        simd_float3 he = tk->halfExtentsM;
        // Cuboid of half-extents (hx, hy, hz) has side^2 = 4*h^2 -> (1/12)*m*(4*hy^2 + 4*hz^2) = (1/3)*m*(hy^2 + hz^2)
        float selfIxx = (1.0f / 3.0f) * m * (he.y * he.y + he.z * he.z);
        float selfIyy = (1.0f / 3.0f) * m * (he.x * he.x + he.z * he.z);
        float selfIzz = (1.0f / 3.0f) * m * (he.x * he.x + he.y * he.y);

        simd_float3 d = tk->localCentroidBody - cg;
        ixx += selfIxx + m * (d.y * d.y + d.z * d.z);
        iyy += selfIyy + m * (d.x * d.x + d.z * d.z);
        izz += selfIzz + m * (d.x * d.x + d.y * d.y);
    }

    ac->body.centerOfMassBody = cg;
    aero_body_set_mass(&ac->body, totalMass, simd_make_float3(ixx, iyy, izz));
}

// Drain `burnedKg` across tanks in descending priority order (symmetrically across equal-priority tanks!)
static void aero_aircraft_consume_fuel(AeroAircraftModel *ac, float burnedKg, float currentG, float dt) {
    AeroMassAndFuelSystem *mf = &ac->massFuel;
    uint32_t nTanks = (mf->tankCount <= AERO_MAX_FUEL_TANKS) ? mf->tankCount : AERO_MAX_FUEL_TANKS;

    // Inverted / negative-G collector accumulator tank (sustained < -0.45G beyond 12s causes temporary fuel starvation)
    if (currentG < -0.45f) {
        mf->negativeGStarveTimerS += dt;
    } else {
        mf->negativeGStarveTimerS = fmaxf(0.0f, mf->negativeGStarveTimerS - 2.5f * dt);
    }

    if (!mf->unlimitedFuel && burnedKg > 0.0f && mf->totalFuelKg > 0.0f) {
        float remainingToBurn = burnedKg;
        for (int pass = 0; pass < 4 && remainingToBurn > 1e-6f; ++pass) {
            float maxPrio = -1e9f;
            for (uint32_t i = 0; i < nTanks; ++i) {
                if (mf->tanks[i].currentFuelKg > 1e-4f && mf->tanks[i].burnPriority > maxPrio) {
                    maxPrio = mf->tanks[i].burnPriority;
                }
            }
            if (maxPrio < -1e8f) {
                break; // All tanks empty
            }

            float groupFuel = 0.0f;
            for (uint32_t i = 0; i < nTanks; ++i) {
                if (mf->tanks[i].currentFuelKg > 1e-4f && fabsf(mf->tanks[i].burnPriority - maxPrio) < 0.05f) {
                    groupFuel += mf->tanks[i].currentFuelKg;
                }
            }
            if (groupFuel <= 1e-5f) break;

            float takeFromGroup = fminf(remainingToBurn, groupFuel);
            for (uint32_t i = 0; i < nTanks; ++i) {
                if (mf->tanks[i].currentFuelKg > 1e-4f && fabsf(mf->tanks[i].burnPriority - maxPrio) < 0.05f) {
                    float share = mf->tanks[i].currentFuelKg / groupFuel;
                    mf->tanks[i].currentFuelKg = fmaxf(0.0f, mf->tanks[i].currentFuelKg - takeFromGroup * share);
                }
            }
            remainingToBurn -= takeFromGroup;
        }
        aero_aircraft_recompute_mass_properties(ac);
    }

    bool outOfFuel = (!mf->unlimitedFuel) && (mf->totalFuelKg <= 0.05f);
    bool negGStarved = (mf->negativeGStarveTimerS > 12.0f);
    mf->fuelStarved = outOfFuel || negGStarved;
}

void aero_aircraft_set_fuel_fraction(AeroAircraftModel *ac, float fuelFraction01) {
    if (!ac) return;
    AeroMassAndFuelSystem *mf = &ac->massFuel;
    uint32_t nTanks = (mf->tankCount <= AERO_MAX_FUEL_TANKS) ? mf->tankCount : AERO_MAX_FUEL_TANKS;

    float totalCap = 0.0f;
    for (uint32_t i = 0; i < nTanks; ++i) {
        totalCap += fmaxf(mf->tanks[i].capacityKg, 0.0f);
        mf->tanks[i].currentFuelKg = 0.0f;
    }

    float frac = aero_ac_clampf(isfinite(fuelFraction01) ? fuelFraction01 : 0.55f, 0.0f, 1.0f);
    float fuelToDistribute = frac * totalCap;

    // Fill lowest burnPriority tanks FIRST (fuselage -> wing), which is the exact inverse of burn order!
    for (int pass = 0; pass < 4 && fuelToDistribute > 1e-4f; ++pass) {
        float minPrio = 1e9f;
        for (uint32_t i = 0; i < nTanks; ++i) {
            float space = mf->tanks[i].capacityKg - mf->tanks[i].currentFuelKg;
            if (space > 1e-4f && mf->tanks[i].burnPriority < minPrio) {
                minPrio = mf->tanks[i].burnPriority;
            }
        }
        if (minPrio > 1e8f) break;

        float groupSpace = 0.0f;
        for (uint32_t i = 0; i < nTanks; ++i) {
            float space = mf->tanks[i].capacityKg - mf->tanks[i].currentFuelKg;
            if (space > 1e-4f && fabsf(mf->tanks[i].burnPriority - minPrio) < 0.05f) {
                groupSpace += space;
            }
        }
        if (groupSpace <= 1e-4f) break;

        float addGroup = fminf(fuelToDistribute, groupSpace);
        for (uint32_t i = 0; i < nTanks; ++i) {
            float space = mf->tanks[i].capacityKg - mf->tanks[i].currentFuelKg;
            if (space > 1e-4f && fabsf(mf->tanks[i].burnPriority - minPrio) < 0.05f) {
                float share = space / groupSpace;
                mf->tanks[i].currentFuelKg += addGroup * share;
            }
        }
        fuelToDistribute -= addGroup;
    }

    mf->negativeGStarveTimerS = 0.0f;
    aero_aircraft_recompute_mass_properties(ac);
    mf->fuelStarved = (!mf->unlimitedFuel) && (mf->totalFuelKg <= 0.05f);
}

void aero_aircraft_set_payload_mass(AeroAircraftModel *ac, float payloadMassKg) {
    if (!ac) return;
    ac->massFuel.payloadMassKg = fmaxf(0.0f, isfinite(payloadMassKg) ? payloadMassKg : 0.0f);
    aero_aircraft_recompute_mass_properties(ac);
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

    AeroAtmosphereState atmo = sky_local_air(ac, evalBody->positionWorld.y);
    simd_float3 vAirWorld = evalBody->velocityWorld - ac->ambientWindWorld;
    simd_float3 vAirBody  = simd_act(simd_conjugate(evalBody->orientation), vAirWorld);
    float tas             = simd_length(vAirBody);
    float mach            = (atmo.speedOfSoundMps > 1.0f) ? (tas / atmo.speedOfSoundMps) : 0.0f;

    float alphaBody = 0.0f;
    float betaBody  = 0.0f;
    if (tas > 0.5f) {
        alphaBody = atan2f(-vAirBody.y, -vAirBody.z);
        betaBody  = asinf(aero_ac_clampf(vAirBody.x / tas, -1.0f, 1.0f));
    }

    // Query terrain height under CG for Wing-in-Ground-Effect (WIGE)
    float groundY = 0.0f;
    simd_float3 groundNorm = simd_make_float3(0.0f, 1.0f, 0.0f);
    if (groundFn != NULL) {
        groundFn(evalBody->positionWorld.x, evalBody->positionWorld.z, groundContext, &groundY, &groundNorm);
    }
    float agl = fmaxf(0.5f, evalBody->positionWorld.y - groundY);
    float geDragFactor = 1.0f;
    float geLiftBoost  = 1.0f;
    aero_compute_ground_effect(agl, F22_REFERENCE_WINGSPAN_M, &geDragFactor, &geLiftBoost);

    // 1. Aerodynamic surface elements (apply ground effect primarily to horizontal lifting surfaces)
    for (uint32_t i = 0; i < ac->surfaceCount; ++i) {
        bool isHorizontalWing = (ac->surfaces[i].liftNormalBody.y > 0.75f);
        float surfGeDrag = isHorizontalWing ? geDragFactor : 1.0f;
        float surfGeLift = isHorizontalWing ? geLiftBoost  : 1.0f;

        if (commitComponentTelemetry) {
            simd_float3 fBody = aero_surface_evaluate_force_detailed(
                &ac->surfaces[i],
                evalBody,
                &atmo,
                mach,
                ac->actuatedAirbrake,
                surfGeDrag,
                surfGeLift
            );
            aero_body_add_force_at_local_point(evalBody, fBody, ac->surfaces[i].localPosition);
        } else {
            AeroSurfaceElement tempSurf = ac->surfaces[i];
            simd_float3 fBody = aero_surface_evaluate_force_detailed(
                &tempSurf,
                evalBody,
                &atmo,
                mach,
                ac->actuatedAirbrake,
                surfGeDrag,
                surfGeLift
            );
            aero_body_add_force_at_local_point(evalBody, fBody, tempSurf.localPosition);
        }
    }

    // Parasitic landing-gear & bay door drag when deployed in flight
    if (ac->gearDeployRatio > 0.02f && tas > 1.0f) {
        float qDyn           = 0.5f * atmo.densityKgM3 * tas * tas;
        float gearDragArea   = 1.15f * ac->gearDeployRatio;
        simd_float3 fGearDrag = (-vAirBody / tas) * (qDyn * gearDragArea);
        aero_body_add_force_at_local_point(evalBody, fGearDrag, simd_make_float3(0.0f, -0.45f, 0.20f));
    }

    // 2. Twin F119-PW-100 thermodynamic cycle thrust (Gross Nozzle Momentum - Inlet Ram Drag + 2D TVC)
    for (uint32_t i = 0; i < ac->thrusterCount; ++i) {
        if (commitComponentTelemetry) {
            simd_float3 fThrust = aero_thruster_evaluate_thermodynamics(
                &ac->thrusters[i], &atmo, tas, mach, alphaBody, betaBody
            );
            aero_body_add_force_at_local_point(evalBody, fThrust, ac->thrusters[i].localNozzlePos);
        } else {
            AeroThruster tempThr = ac->thrusters[i];
            simd_float3 fThrust  = aero_thruster_evaluate_thermodynamics(
                &tempThr, &atmo, tas, mach, alphaBody, betaBody
            );
            aero_body_add_force_at_local_point(evalBody, fThrust, tempThr.localNozzlePos);
        }
    }

    // Arc 07 game assistance. Evaluate a small damped moment on every
    // trial body, never writing orientation or velocity after integration.
    if (ac->skyProfile == 2 && !ac->telemetry.weightOnWheels) {
        float authority = aero_ac_clampf((agl - 3.f) / 20.f, 0.f, 1.f);
        float blend = authority * authority * (3.f - 2.f * authority);
        simd_float3 aid = simd_make_float3(1.8f * ac->actuatedPitch,
                                          -0.72f * ac->actuatedYaw, -1.1f * ac->actuatedRoll);
        evalBody->accumulatedTorqueBody += (aid - evalBody->angularVelocityBody * .16f)
                                          * evalBody->inertiaBody * blend;
    }
    // 3. Tricycle oleo-pneumatic landing gear ground contact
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
        ac, &workBody, yawPedal, wheelBrake, dt, groundFn, groundContext, false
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

static float aero_compute_weight_limited_max_g(const AeroAircraftModel *ac) {
    float designMaxG = fmaxf(ac->sas.maxPositiveG, 2.0f);
    float refWeight  = (ac->massFuel.designMaxGWeightKg > 1000.0f) ? ac->massFuel.designMaxGWeightKg : 24800.0f;
    float massRatio  = refWeight / fmaxf(ac->body.massKg, 1000.0f);
    return designMaxG * aero_ac_clampf(massRatio, 0.55f, 1.0f);
}

static void aero_aircraft_refresh_telemetry_and_rig(
    AeroAircraftModel *ac,
    float effectiveThrottle,
    AeroGroundQueryFn groundFn,
    void *groundContext
) {
    AeroAtmosphereState atmo = sky_local_air(ac, ac->body.positionWorld.y);
    simd_float3 vAirWorld = ac->body.velocityWorld - ac->ambientWindWorld;
    simd_float3 vAirBody  = simd_act(simd_conjugate(ac->body.orientation), vAirWorld);
    float tas             = simd_length(vAirBody);
    float mach            = (atmo.speedOfSoundMps > 1.0f) ? (tas / atmo.speedOfSoundMps) : 0.0f;
    float qDyn            = 0.5f * atmo.densityKgM3 * tas * tas;

    float easMps   = tas * sqrtf(fmaxf(0.0f, atmo.densityRatioSigma));
    float easKnots = easMps * 1.94384449f;
    float casMps = atmo.skySectionFlow ? sky_calibrated_speed(mach, atmo.pressurePa)
                                        : aero_airdata_calibrated_airspeed_mps(mach, atmo.pressurePa);
    float casKnots = casMps * 1.94384449f;

    float alphaRad = 0.0f;
    float betaRad  = 0.0f;
    if (tas > 0.5f) {
        alphaRad = atan2f(-vAirBody.y, -vAirBody.z);
        betaRad  = asinf(aero_ac_clampf(vAirBody.x / tas, -1.0f, 1.0f));
    }

    float weightN     = ac->body.massKg * AERO_STANDARD_GRAVITY;
    float gLoadNormal = ac->body.lastNonGravForceBody.y / fmaxf(weightN, 1.0f);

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
    float agl = fmaxf(0.0f, ac->body.positionWorld.y - groundY);
    float geDragFactor = 1.0f;
    aero_compute_ground_effect(agl, F22_REFERENCE_WINGSPAN_M, &geDragFactor, NULL);

    simd_quatf q           = ac->body.orientation;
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
        if (ac->gearDeployRatio > 0.02f) {
            totalDragN += qDyn * (1.15f * ac->gearDeployRatio);
        }

        simd_float3 liftRaw = simd_cross(simd_make_float3(1.0f, 0.0f, 0.0f), vAirBody);
        float liftRawLen    = simd_length(liftRaw);
        if (liftRawLen > 1e-5f) {
            totalLiftN = simd_dot(totalAeroBody, liftRaw / liftRawLen);
        }
    }

    float totalNetThrustN = 0.0f;
    float totalGrossN     = 0.0f;
    float totalRamDragN   = 0.0f;
    float totalFuelFlow   = 0.0f;
    float abSum           = 0.0f;
    float n1Sum           = 0.0f;
    float n2Sum           = 0.0f;
    float egtSum          = 0.0f;
    float etaSum          = 0.0f;
    bool  allFlamedOut    = (ac->thrusterCount > 0);

    for (uint32_t i = 0; i < ac->thrusterCount; ++i) {
        const AeroThruster *th = &ac->thrusters[i];
        totalNetThrustN += th->currentThrustN;
        totalGrossN     += th->grossThrustN;
        totalRamDragN   += th->ramDragN;
        totalFuelFlow   += th->fuelFlowKgS;
        abSum           += th->afterburnerRatio;
        n1Sum           += th->n1FanPct;
        n2Sum           += th->n2CorePct;
        egtSum          += th->egtCelsius;
        etaSum          += th->inletRecoveryEta;
        if (!th->flamedOut) {
            allFlamedOut = false;
        }
    }
    float invN = (ac->thrusterCount > 0) ? (1.0f / (float)ac->thrusterCount) : 0.0f;
    float avgAB = abSum * invN;

    bool wow = false;
    if (ac->gearDeployRatio > 0.5f) {
        for (uint32_t i = 0; i < ac->gearCount; ++i) {
            if (ac->gears[i].onGround) {
                wow = true;
                break;
            }
        }
    }

    float fuelRem  = ac->massFuel.totalFuelKg;
    float fuelCap  = fmaxf(ac->massFuel.maxFuelCapacityKg, 1.0f);
    float endurMin = (totalFuelFlow > 0.01f) ? ((fuelRem / totalFuelFlow) / 60.0f) : 999.0f;
    if (endurMin > 999.0f) endurMin = 999.0f;

    ac->telemetry.trueAirspeedMps         = tas;
    ac->telemetry.indicatedAirspeedKnots  = easKnots;
    ac->telemetry.calibratedAirspeedKnots = casKnots;
    ac->telemetry.machNumber              = mach;
    ac->telemetry.alphaRad                = alphaRad;
    ac->telemetry.betaRad                 = betaRad;
    ac->telemetry.gLoadNormal             = gLoadNormal;
    ac->telemetry.structuralGLimitPos     = aero_compute_weight_limited_max_g(ac);
    ac->telemetry.altitudeMSL             = ac->body.positionWorld.y;
    ac->telemetry.altitudeAGL             = agl;
    ac->telemetry.airDensityKgM3          = atmo.densityKgM3;
    ac->telemetry.dynamicPressurePa       = qDyn;
    ac->telemetry.totalTempKelvin         = atmo.temperatureK * (1.0f + 0.2f * mach * mach);
    ac->telemetry.pitchDeg                = pitchDeg;
    ac->telemetry.rollDeg                 = rollDeg;
    ac->telemetry.headingDeg              = headingDeg;
    ac->telemetry.groundEffectFactor      = geDragFactor;

    ac->telemetry.totalThrustN            = totalNetThrustN;
    ac->telemetry.grossThrustN            = totalGrossN;
    ac->telemetry.ramDragN                = totalRamDragN;
    ac->telemetry.totalDragN              = totalDragN;
    ac->telemetry.totalLiftN              = totalLiftN;
    ac->telemetry.thrustToWeightRatio     = totalNetThrustN / fmaxf(weightN, 1.0f);
    ac->telemetry.specificExcessPowerMps  = ((totalNetThrustN - totalDragN) * tas) / fmaxf(weightN, 1.0f);

    ac->telemetry.effectiveThrottle       = effectiveThrottle;
    ac->telemetry.afterburnerRatio        = avgAB;
    ac->telemetry.avgN1FanPct             = n1Sum * invN;
    ac->telemetry.avgN2CorePct            = n2Sum * invN;
    ac->telemetry.avgEGTCelsius           = egtSum * invN;
    ac->telemetry.inletRecoveryEta        = etaSum * invN;
    ac->telemetry.grossMassKg             = ac->body.massKg;
    ac->telemetry.fuelRemainingKg         = fuelRem;
    ac->telemetry.fuelFraction            = aero_ac_clampf(fuelRem / fuelCap, 0.0f, 1.0f);
    ac->telemetry.totalFuelFlowKgS        = totalFuelFlow;
    ac->telemetry.enduranceMinutes        = endurMin;
    ac->telemetry.cgLongitudinalM         = ac->body.centerOfMassBody.z;

    ac->telemetry.isSupercruising         = (mach > 1.05f) && (avgAB <= 1e-3f) && !wow && !allFlamedOut;
    ac->telemetry.weightOnWheels          = wow;
    ac->telemetry.enginesFlamedOut        = allFlamedOut;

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
    ac->isaTempOffsetK   = 0.0f;
    ac->ambientWindWorld = simd_make_float3(0.0f, 0.0f, 0.0f);

    // Digital FBW Stability Augmentation, Auto-Throttle & Weight-Aware +9G / -3G Envelope Protection
    ac->sas.enabled             = true;
    ac->sas.autoThrottleEnabled = false;
    ac->sas.targetIASDesignKnots = 350.0f;
    ac->sas.targetMachNumber    = 0.85f;
    ac->sas.maxPositiveG        = 9.0f;
    ac->sas.maxNegativeG        = -3.0f;
    ac->sas.maxAlphaProtectRad  = 0.7854f; // ~45 deg
    ac->sas.pitchRateGain       = 0.45f;
    ac->sas.rollRateGain        = 0.25f;
    ac->sas.yawDampingGain      = 0.65f;

    // ------------------------------------------------------------------------
    // Distributed Mass, CG & 4-Tank Internal JP-8 Fuel System
    // Operating Empty Weight (OEW) = 19,700 kg; Max Internal Fuel = 8,200 kg
    // Default tactical load = 4,500 kg (~54.9%) -> Total combat mass = 24,200 kg
    // ------------------------------------------------------------------------
    ac->massFuel.emptyMassKg        = 19700.0f;
    ac->massFuel.emptyInertiaBody   = simd_make_float3(145000.0f, 192000.0f, 51500.0f);
    ac->massFuel.emptyCGBody        = simd_make_float3(0.0f, 0.0f, -0.02f);
    ac->massFuel.payloadMassKg      = 0.0f;
    ac->massFuel.payloadPosBody     = simd_make_float3(0.0f, -0.25f, -0.10f);
    ac->massFuel.designMaxGWeightKg = 24800.0f;
    ac->massFuel.unlimitedFuel      = false;

    ac->massFuel.tankCount = 4;
    // Tank 0 & 1: Left & Right Integral Wing Tanks (burn first: priority 2.0 -> lowers roll inertia!)
    ac->massFuel.tanks[0] = (AeroFuelTank){
        .localCentroidBody = simd_make_float3(-2.85f, 0.05f, +0.38f),
        .halfExtentsM      = simd_make_float3(1.65f, 0.18f, 1.45f),
        .capacityKg        = 1500.0f,
        .currentFuelKg     = 0.0f,
        .burnPriority      = 2.0f
    };
    ac->massFuel.tanks[1] = (AeroFuelTank){
        .localCentroidBody = simd_make_float3(+2.85f, 0.05f, +0.38f),
        .halfExtentsM      = simd_make_float3(1.65f, 0.18f, 1.45f),
        .capacityKg        = 1500.0f,
        .currentFuelKg     = 0.0f,
        .burnPriority      = 2.0f
    };
    // Tank 2 & 3: Forward & Aft Fuselage Main Tanks (CG-balanced burn: priority 1.0)
    ac->massFuel.tanks[2] = (AeroFuelTank){
        .localCentroidBody = simd_make_float3(0.0f, 0.12f, -2.10f),
        .halfExtentsM      = simd_make_float3(0.85f, 0.50f, 1.35f),
        .capacityKg        = 2500.0f,
        .currentFuelKg     = 0.0f,
        .burnPriority      = 1.0f
    };
    ac->massFuel.tanks[3] = (AeroFuelTank){
        .localCentroidBody = simd_make_float3(0.0f, 0.14f, +1.96f),
        .halfExtentsM      = simd_make_float3(0.95f, 0.48f, 1.50f),
        .capacityKg        = 2700.0f,
        .currentFuelKg     = 0.0f,
        .burnPriority      = 1.0f
    };

    aero_body_init(
        &ac->body,
        24200.0f,
        simd_make_float3(165000.0f, 215000.0f, 62000.0f),
        simd_make_float3(0.0f, initialAltitudeMSL, 0.0f),
        simd_make_float3(0.0f, 0.0f, 0.0f),
        simd_quaternion(0.0f, 0.0f, 0.0f, 1.0f)
    );
    aero_aircraft_set_fuel_fraction(ac, 4500.0f / 8200.0f);

    // ------------------------------------------------------------------------
    // 8 Physical Aerodynamic Surface Panels (with Quarter-Chord Sweep Angles)
    // ------------------------------------------------------------------------
    ac->surfaceCount = 8;

    const float sweep42 = 42.0f * ((float)M_PI / 180.0f);
    AeroAirfoilProfile wingProf = {
        .clSlopePerRad        = 3.85f,
        .clZeroAlpha          = 0.038f,
        .clMax                = 1.45f,
        .stallAlphaRad        = 0.40f,
        .cd0Subsonic          = 0.0082f,
        .transonicWaveDrag    = 0.0115f,
        .controlEffectiveness = 0.55f,
        .sweepAngleRad        = sweep42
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
        .cd0Subsonic          = 0.0088f,
        .transonicWaveDrag    = 0.0105f,
        .controlEffectiveness = 1.45f,
        .sweepAngleRad        = sweep42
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

    const float cantRad = 28.0f * ((float)M_PI / 180.0f);
    const float c28     = cosf(cantRad);
    const float s28     = sinf(cantRad);
    AeroAirfoilProfile vtailProf = {
        .clSlopePerRad        = 2.80f,
        .clZeroAlpha          = 0.0f,
        .clMax                = 1.30f,
        .stallAlphaRad        = 0.42f,
        .cd0Subsonic          = 0.0088f,
        .transonicWaveDrag    = 0.0105f,
        .controlEffectiveness = 0.65f,
        .sweepAngleRad        = 38.0f * ((float)M_PI / 180.0f)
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

    AeroAirfoilProfile fuseLiftProf = {
        .clSlopePerRad        = 3.20f,
        .clZeroAlpha          = 0.055f,
        .clMax                = 1.35f,
        .stallAlphaRad        = 0.48f,
        .cd0Subsonic          = 0.0052f,
        .transonicWaveDrag    = 0.0068f,
        .controlEffectiveness = 0.0f,
        .sweepAngleRad        = 55.0f * ((float)M_PI / 180.0f)
    };
    ac->surfaces[6] = aero_make_surface(
        AeroSurfaceRoleFuselageLiftBody,
        simd_make_float3(0.0f, 0.0f, -0.45f),
        simd_make_float3(0.0f, 1.0f, 0.0f),
        30.0f, 1.45f, 0.72f, fuseLiftProf,
        0.0f, 0.0f, 0.0f, 0.045f
    );

    AeroAirfoilProfile fuseSideProf = {
        .clSlopePerRad        = 1.25f,
        .clZeroAlpha          = 0.0f,
        .clMax                = 0.95f,
        .stallAlphaRad        = 0.45f,
        .cd0Subsonic          = 0.0076f,
        .transonicWaveDrag    = 0.0085f,
        .controlEffectiveness = 0.0f,
        .sweepAngleRad        = 55.0f * ((float)M_PI / 180.0f)
    };
    ac->surfaces[7] = aero_make_surface(
        AeroSurfaceRoleFuselageSideBody,
        simd_make_float3(0.0f, 0.10f, -0.20f),
        simd_make_float3(1.0f, 0.0f, 0.0f),
        14.0f, 0.85f, 0.65f, fuseSideProf,
        0.0f, 0.0f, 0.0f, 0.0f
    );

    // ------------------------------------------------------------------------
    // 2 Twin Pratt & Whitney F119-PW-100 Dual-Spool Low-Bypass Turbofans
    // ------------------------------------------------------------------------
    ac->thrusterCount = 2;
    const float maxTvcRad = 20.0f * ((float)M_PI / 180.0f);
    for (uint32_t i = 0; i < 2; ++i) {
        float xPos = (i == 0) ? -0.72f : +0.72f;
        ac->thrusters[i].localNozzlePos        = simd_make_float3(xPos, 0.0f, 8.55f);
        ac->thrusters[i].nominalThrustDirBody  = simd_make_float3(0.0f, 0.0f, -1.0f);
        ac->thrusters[i].maxDryThrustSL_N      = 116000.0f;
        ac->thrusters[i].maxAfterburnerSL_N    = 40000.0f;
        ac->thrusters[i].designAirMassFlowKgS  = 124.0f; // Authentic ultra-low-bypass (~0.30 BPR) F119 airflow for high dry Ve!
        ac->thrusters[i].spoolRatePerSec       = 1.85f;
        ac->thrusters[i].maxPitchVectorRad     = maxTvcRad;
        ac->thrusters[i].maxYawVectorRad       = 0.0f;
        ac->thrusters[i].tsfcDryBaseKgNs       = 2.20e-5f; // ~0.78 lb/(lbf*hr)
        ac->thrusters[i].tsfcAfterburnerKgNs   = 6.10e-5f; // ~2.15 lb/(lbf*hr)
    }

    // ------------------------------------------------------------------------
    // 3-Point Tricycle Oleo-Pneumatic Landing Gear
    // ------------------------------------------------------------------------
    ac->gearCount = 3;
    ac->gears[0].localMountPos      = simd_make_float3(0.0f, -0.65f, -5.20f);
    ac->gears[0].strutLengthM       = 1.45f;
    ac->gears[0].springStiffnessNpm = 240000.0f;
    ac->gears[0].damperNsPm         = 52000.0f;
    ac->gears[0].rollingFriction    = 0.018f;
    ac->gears[0].brakeFriction      = 0.35f;
    ac->gears[0].lateralGrip        = 0.85f;
    ac->gears[0].maxSteerRad        = 0.52f;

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

    aero_aircraft_recompute_mass_properties(ac);

    simd_float3 spawnPos = posWorld;
    if (onRunway && spawnPos.y < 1.50f) {
        spawnPos.y += 1.84f;
    }

    float headingRad = headingDeg * ((float)M_PI / 180.0f);
    simd_quatf qHeading = simd_quaternion(-headingRad, simd_make_float3(0.0f, 1.0f, 0.0f));
    qHeading = aero_ac_normalize_quat(qHeading);

    AeroAtmosphereState atmo = aero_atmosphere_isa_with_offset(spawnPos.y, ac->isaTempOffsetK, ac->ambientWindWorld);
    float M = fmaxf(0.0f, machNumber);
    float speed = M * atmo.speedOfSoundMps;
    simd_float3 fwdWorld = simd_act(qHeading, simd_make_float3(0.0f, 0.0f, -1.0f));

    ac->body.positionWorld       = spawnPos;
    ac->body.velocityWorld       = fwdWorld * speed;
    ac->body.orientation         = qHeading;
    ac->body.angularVelocityBody = simd_make_float3(0.0f, 0.0f, 0.0f);
    aero_body_clear_forces(&ac->body);

    ac->gearDeployRatio        = onRunway ? 1.0f : 0.0f;
    ac->actuatedPitch          = 0.0f;
    ac->actuatedRoll           = 0.0f;
    ac->actuatedYaw            = 0.0f;
    ac->actuatedAirbrake       = 0.0f;
    ac->autoThrottleIntegrator = 0.0f;
    ac->massFuel.negativeGStarveTimerS = 0.0f;
    ac->massFuel.fuelStarved   = (!ac->massFuel.unlimitedFuel) && (ac->massFuel.totalFuelKg <= 0.05f);

    for (uint32_t i = 0; i < ac->surfaceCount; ++i) {
        ac->surfaces[i].currentDeflectionRad = 0.0f;
    }

    float initPLA = onRunway ? ((M > 0.05f) ? 0.45f : 0.0f)
                             : ((M >= 1.0f) ? 0.80f : 0.62f);
    for (uint32_t i = 0; i < ac->thrusterCount; ++i) {
        aero_thruster_update_fadec_detailed(
            &ac->thrusters[i],
            initPLA,
            0.0f,
            0.0f,
            &atmo,
            M,
            onRunway,
            ac->massFuel.fuelStarved,
            0.0f
        );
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
    aero_aircraft_refresh_telemetry_and_rig(ac, initPLA, NULL, NULL);

    // Sync Auto-Throttle targets to initial flight condition
    ac->sas.targetIASDesignKnots = fmaxf(145.0f, ac->telemetry.calibratedAirspeedKnots);
    ac->sas.targetMachNumber     = fmaxf(0.35f, ac->telemetry.machNumber);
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

    AeroAtmosphereState atmoNow = sky_local_air(ac, ac->body.positionWorld.y);

    // 0. FADEC Auto-Throttle (Mach / CAS Speed-Hold Controller) when engaged in flight
    float commandedPLA = pilotThrottle;
    if (ac->sas.autoThrottleEnabled && !ac->telemetry.weightOnWheels && !ac->massFuel.fuelStarved) {
        float speedErrMps = 0.0f;
        if (ac->sas.targetMachNumber >= 0.90f || ac->telemetry.machNumber >= 0.92f) {
            float tgtM = fmaxf(0.35f, ac->sas.targetMachNumber);
            speedErrMps = (tgtM - ac->telemetry.machNumber) * atmoNow.speedOfSoundMps;
        } else {
            float tgtKts = fmaxf(135.0f, ac->sas.targetIASDesignKnots);
            speedErrMps = (tgtKts - ac->telemetry.calibratedAirspeedKnots) * 0.514444f;
        }
        ac->autoThrottleIntegrator = aero_ac_clampf(
            ac->autoThrottleIntegrator + speedErrMps * 0.008f * stepDt,
            -0.35f,
            0.45f
        );
        // Feedforward drag-matching PLA + PI speed error loop (caps at 0.80 dry MIL unless error > 18 m/s)
        float maxDryEach = (ac->thrusterCount > 0) ? (ac->thrusters[0].maxDryThrustSL_N * (float)ac->thrusterCount) : 232000.0f;
        float ffPLA = aero_ac_clampf((ac->telemetry.totalDragN / fmaxf(maxDryEach * atmoNow.densityRatioSigma, 25000.0f)) * 0.58f, 0.08f, 0.78f);
        float rawPLA = ffPLA + 0.022f * speedErrMps + ac->autoThrottleIntegrator;
        if (speedErrMps < 18.0f && ac->sas.targetMachNumber < 1.70f) {
            rawPLA = fminf(rawPLA, 0.80f); // Prefer fuel-efficient dry power / supercruise unless large deficit
        }
        commandedPLA = aero_ac_clampf(rawPLA, 0.0f, 1.0f);
    }

    // 1. Flight Control System (Digital FBW SAS + Weight-Scaled Closed-Loop G-Limiter vs Direct Stick)
    float cmdPitch = pilotPitch;
    float cmdRoll  = pilotRoll;
    float cmdYaw   = pilotYaw;

    if (ac->sas.enabled) {
        simd_float3 omega = ac->body.angularVelocityBody;
        float tas         = ac->telemetry.trueAirspeedMps;
        float mach        = ac->telemetry.machNumber;
        float currentG    = ac->telemetry.gLoadNormal;
        float alphaRad    = ac->telemetry.alphaRad;
        bool wow          = ac->telemetry.weightOnWheels;
        float qDyn        = 0.5f * atmoNow.densityKgM3 * tas * tas;

        cmdRoll = pilotRoll + ac->sas.rollRateGain * omega.z;
        cmdYaw  = pilotYaw  + ac->sas.yawDampingGain * omega.y - 0.35f * ac->telemetry.betaRad;

        if (wow && tas < 35.0f) {
            cmdPitch = pilotPitch - ac->sas.pitchRateGain * omega.x;
        } else if (wow) {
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
                float climbRate = ac->body.velocityWorld.y * (ac->skyProfile ? upBody.y : 1.f);
                qCmd = 0.10f * aero_ac_clampf(upBody.y - currentG, -0.8f, 0.8f)
                     - 0.0025f * aero_ac_clampf(climbRate, -40.0f, 40.0f);
                ffTrim = 0.0f;
            } else {
                qCmd   = pilotPitch * 0.90f;
                ffTrim = (tas > 55.0f) ? (2.15f * alphaRad) : 0.0f;
            }

            if (tas > 45.0f) {
                // Gross-weight-aware structural G ceiling (protects heavy full-fuel wing root spars!)
                float maxPosG = aero_compute_weight_limited_max_g(ac);
                float maxNegG = fminf(ac->sas.maxNegativeG, -1.0f);
                float weightN = ac->body.massKg * AERO_STANDARD_GRAVITY;

                // Account for Prandtl-Glauert compressibility boost on wing-body dCL/dAlpha (~394 m^2/rad incompressible)
                float cos42 = 0.74314f;
                float compBoost = 1.0f;
                if (mach <= 0.95f) {
                    compBoost = 1.0f / sqrtf(fmaxf(0.52f, 1.0f - (mach * cos42) * (mach * cos42)));
                } else {
                    compBoost = 1.0f / sqrtf(1.0f + 0.52f * (mach - 1.0f) * (mach - 1.0f));
                }
                float effWingLiftAreaSlope = 394.0f * compBoost;

                float maxAlphaLim = (ac->sas.maxAlphaProtectRad > 0.1f) ? ac->sas.maxAlphaProtectRad : 0.7854f;
                float alphaMaxG = ((maxPosG * weightN) / fmaxf(qDyn, 500.0f) - 4.10f) / effWingLiftAreaSlope;
                float alphaMinG = ((maxNegG * weightN) / fmaxf(qDyn, 500.0f) - 4.10f) / effWingLiftAreaSlope;
                alphaMaxG = aero_ac_clampf(alphaMaxG, 0.022f, maxAlphaLim);
                alphaMinG = aero_ac_clampf(alphaMinG, -0.42f, -0.020f);

                float qSteadyMax = ((maxPosG - upBody.y) * AERO_STANDARD_GRAVITY) / tas;
                float qSteadyMin = ((maxNegG - upBody.y) * AERO_STANDARD_GRAVITY) / tas;

                float qUpper = qSteadyMax + 2.85f * (alphaMaxG - alphaRad);
                float qLower = qSteadyMin + 2.85f * (alphaMinG - alphaRad);

                if (currentG > maxPosG) {
                    qUpper -= 0.30f * (currentG - maxPosG);
                } else if (currentG < maxNegG) {
                    qLower -= 0.30f * (currentG - maxNegG);
                }

                qCmd = aero_ac_clampf(qCmd, qLower, qUpper);
            }

            float gainScale = aero_ac_clampf(24000.0f / fmaxf(qDyn, 3000.0f), ac->skyProfile ? 0.25f : 0.70f, 3.20f);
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

    if (ac->skyStarterTick) {
        commandedPLA = 0.f;
        pilotBrake = 1.f;
    }
    // 3. Apply control mixing to surface panels & Dual-Spool FADEC/2D-TVC thrusters
    for (uint32_t i = 0; i < ac->surfaceCount; ++i) {
        AeroSurfaceElement *s = &ac->surfaces[i];
        s->currentDeflectionRad =
            s->pitchMixRad * ac->actuatedPitch +
            s->rollMixRad  * ac->actuatedRoll  +
            s->yawMixRad   * ac->actuatedYaw;
    }

    // 2D TVC pitch vectoring schedules smoothly down at high supersonic Mach (> 1.35)
    float tvcMachSched = (ac->telemetry.machNumber > 1.35f)
        ? aero_ac_clampf(1.0f - 0.55f * (ac->telemetry.machNumber - 1.35f), 0.30f, 1.0f)
        : 1.0f;

    for (uint32_t i = 0; i < ac->thrusterCount; ++i) {
        aero_thruster_update_fadec_detailed(
            &ac->thrusters[i],
            commandedPLA,
            ac->actuatedPitch * tvcMachSched,
            ac->actuatedYaw,
            &atmoNow,
            ac->telemetry.machNumber,
            ac->skyStarterTick || ac->telemetry.weightOnWheels,
            ac->massFuel.fuelStarved,
            ac->skyStarterTick ? 0.f : stepDt
        );
        if (ac->skyStarterTick && !ac->massFuel.fuelStarved)
            sky_start_phase(&ac->thrusters[i], atmoNow.temperatureK, ac->skyStarterTick);
    }
    if (ac->skyStarterTick && ++ac->skyStarterTick > 720u) ac->skyStarterTick = 0u;

    // 4. Advance 6-DoF rigid-body dynamics (Symplectic Euler or 4th-Order Runge-Kutta)
    if (ac->integrator == AeroIntegratorSymplecticEuler) {
        aero_aircraft_accumulate_forces_on_body(
            ac, &ac->body, pilotYaw, pilotBrake, stepDt, groundFn, groundContext, true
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

        // Synchronize live panel/thruster/gear force & fuel-flow telemetry with post-RK4 state
        aero_aircraft_accumulate_forces_on_body(
            ac, &ac->body, pilotYaw, pilotBrake, stepDt, groundFn, groundContext, true
        );
    }

    // 5. Drain burned JP-8 fuel from priority-sequenced tanks & update dynamic mass, CG, and inertia tensor!
    float totalBurnRateKgS = 0.0f;
    for (uint32_t i = 0; i < ac->thrusterCount; ++i) {
        totalBurnRateKgS += ac->thrusters[i].fuelFlowKgS;
    }
    float postStepG = ac->body.lastNonGravForceBody.y / fmaxf(ac->body.massKg * AERO_STANDARD_GRAVITY, 1.0f);
    aero_aircraft_consume_fuel(ac, totalBurnRateKgS * stepDt, postStepG, stepDt);

    // 6. Refresh exported flight telemetry and 3D visual articulation rig
    aero_aircraft_refresh_telemetry_and_rig(ac, commandedPLA, groundFn, groundContext);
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

    AeroAtmosphereState atmo = aero_atmosphere_isa_with_offset(
        altitudeMSL,
        ac->isaTempOffsetK,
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
        simd_float3 liftDir = simd_make_float3(0.0f, cosf(alphaRad), -sinf(alphaRad));
        simd_float3 dragDir = simd_make_float3(0.0f, sinf(alphaRad),  cosf(alphaRad));
        liftN = simd_dot(totalForceBody, liftDir);
        dragN = simd_dot(totalForceBody, dragDir);
    }

    if (outLiftN)         *outLiftN         = liftN;
    if (outDragN)         *outDragN         = dragN;
    if (outPitchMomentNm) *outPitchMomentNm = totalMomentBody.x;
}

void aero_aircraft_engine_test_stand_eval(
    const AeroAircraftModel *ac,
    float altitudeMSL,
    float machNumber,
    float throttlePLA,
    float *outGrossThrustN,
    float *outRamDragN,
    float *outNetThrustN,
    float *outFuelFlowKgS
) {
    if (!ac || ac->thrusterCount == 0) {
        if (outGrossThrustN) *outGrossThrustN = 0.0f;
        if (outRamDragN)     *outRamDragN     = 0.0f;
        if (outNetThrustN)   *outNetThrustN   = 0.0f;
        if (outFuelFlowKgS)  *outFuelFlowKgS  = 0.0f;
        return;
    }

    AeroAtmosphereState atmo = aero_atmosphere_isa_with_offset(
        altitudeMSL,
        ac->isaTempOffsetK,
        simd_make_float3(0.0f, 0.0f, 0.0f)
    );
    float M   = fmaxf(0.0f, machNumber);
    float tas = M * atmo.speedOfSoundMps;

    float sumGross = 0.0f;
    float sumRam   = 0.0f;
    float sumNet   = 0.0f;
    float sumFuel  = 0.0f;

    for (uint32_t i = 0; i < ac->thrusterCount; ++i) {
        AeroThruster th = ac->thrusters[i];
        // Steady-state FADEC spool evaluation (dt = 0 snaps to steady governor state)
        aero_thruster_update_fadec_detailed(
            &th, throttlePLA, 0.0f, 0.0f, &atmo, M, (altitudeMSL < 5.0f && M < 0.05f), false, 0.0f
        );
        (void)aero_thruster_evaluate_thermodynamics(&th, &atmo, tas, M, 0.0f, 0.0f);
        sumGross += th.grossThrustN;
        sumRam   += th.ramDragN;
        sumNet   += th.currentThrustN;
        sumFuel  += th.fuelFlowKgS;
    }

    if (outGrossThrustN) *outGrossThrustN = sumGross;
    if (outRamDragN)     *outRamDragN     = sumRam;
    if (outNetThrustN)   *outNetThrustN   = sumNet;
    if (outFuelFlowKgS)  *outFuelFlowKgS  = sumFuel;
}
