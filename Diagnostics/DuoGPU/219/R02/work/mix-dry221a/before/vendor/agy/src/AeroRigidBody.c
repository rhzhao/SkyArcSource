#include "AeroPhysicsCore.h"
#include <math.h>
#include <string.h>

static simd_quatf aero_normalize_quat_safe(simd_quatf q) {
    float len = simd_length(q.vector);
    if (!isfinite(len) || len < 1e-7f) {
        return simd_quaternion(0.0f, 0.0f, 0.0f, 1.0f);
    }
    simd_quatf out;
    out.vector = q.vector / len;
    return out;
}

void aero_body_set_mass(AeroRigidBody *body, float massKg, simd_float3 inertiaBody) {
    if (!body) {
        return;
    }
    float m  = (isfinite(massKg) && massKg > 1.0f) ? massKg : 1.0f;
    float ix = (isfinite(inertiaBody.x) && inertiaBody.x > 1.0f) ? inertiaBody.x : 1.0f;
    float iy = (isfinite(inertiaBody.y) && inertiaBody.y > 1.0f) ? inertiaBody.y : 1.0f;
    float iz = (isfinite(inertiaBody.z) && inertiaBody.z > 1.0f) ? inertiaBody.z : 1.0f;

    body->massKg         = m;
    body->inertiaBody    = simd_make_float3(ix, iy, iz);
    body->invInertiaBody = simd_make_float3(1.0f / ix, 1.0f / iy, 1.0f / iz);
}

void aero_body_clear_forces(AeroRigidBody *body) {
    if (!body) {
        return;
    }
    body->accumulatedForceWorld = simd_make_float3(0.0f, 0.0f, 0.0f);
    body->accumulatedTorqueBody = simd_make_float3(0.0f, 0.0f, 0.0f);
    body->lastNonGravForceBody  = simd_make_float3(0.0f, 0.0f, 0.0f);
}

void aero_body_init(
    AeroRigidBody *body,
    float massKg,
    simd_float3 inertiaBody,
    simd_float3 initialPosWorld,
    simd_float3 initialVelWorld,
    simd_quatf initialOrientation
) {
    if (!body) {
        return;
    }
    memset(body, 0, sizeof(*body));
    aero_body_set_mass(body, massKg, inertiaBody);
    body->centerOfMassBody    = simd_make_float3(0.0f, 0.0f, 0.0f);
    body->positionWorld       = initialPosWorld;
    body->velocityWorld       = initialVelWorld;
    body->orientation         = aero_normalize_quat_safe(initialOrientation);
    body->angularVelocityBody = simd_make_float3(0.0f, 0.0f, 0.0f);
    aero_body_clear_forces(body);
}

void aero_body_add_force_world(AeroRigidBody *body, simd_float3 forceWorld) {
    if (!body) {
        return;
    }
    body->accumulatedForceWorld += forceWorld;
    body->lastNonGravForceBody  += simd_act(simd_conjugate(body->orientation), forceWorld);
}

void aero_body_add_force_body(AeroRigidBody *body, simd_float3 forceBody) {
    if (!body) {
        return;
    }
    body->accumulatedForceWorld += simd_act(body->orientation, forceBody);
    body->lastNonGravForceBody  += forceBody;
}

void aero_body_add_torque_body(AeroRigidBody *body, simd_float3 torqueBody) {
    if (!body) {
        return;
    }
    body->accumulatedTorqueBody += torqueBody;
}

void aero_body_add_force_at_local_point(
    AeroRigidBody *body,
    simd_float3 forceBody,
    simd_float3 localPointBody
) {
    if (!body) {
        return;
    }
    body->accumulatedForceWorld += simd_act(body->orientation, forceBody);
    body->lastNonGravForceBody  += forceBody;

    simd_float3 momentArm = localPointBody - body->centerOfMassBody;
    body->accumulatedTorqueBody += simd_cross(momentArm, forceBody);
}

simd_float3 aero_body_air_velocity_at_local_point(
    const AeroRigidBody *body,
    simd_float3 localPointBody,
    simd_float3 windWorld
) {
    if (!body) {
        return simd_make_float3(0.0f, 0.0f, 0.0f);
    }
    simd_float3 vAirWorld = body->velocityWorld - windWorld;
    simd_float3 vAirBody  = simd_act(simd_conjugate(body->orientation), vAirWorld);
    simd_float3 momentArm = localPointBody - body->centerOfMassBody;
    return vAirBody + simd_cross(body->angularVelocityBody, momentArm);
}

void aero_body_integrate_symplectic_euler(AeroRigidBody *body, float dt, bool applyGravity) {
    if (!body || !isfinite(dt) || dt <= 0.0f) {
        return;
    }

    // 1. Linear semi-implicit (symplectic) Euler integration
    simd_float3 accelWorld = body->accumulatedForceWorld / body->massKg;
    if (applyGravity) {
        accelWorld.y -= AERO_STANDARD_GRAVITY;
    }
    body->velocityWorld += accelWorld * dt;
    body->positionWorld += body->velocityWorld * dt;

    // 2. Euler rigid-body rotational equations: I * dOmega/dt = tau - omega x (I * omega)
    simd_float3 omega = body->angularVelocityBody;
    simd_float3 Iw    = body->inertiaBody * omega;
    simd_float3 gyro  = simd_cross(omega, Iw);
    simd_float3 alpha = (body->accumulatedTorqueBody - gyro) * body->invInertiaBody;

    omega += alpha * dt;
    body->angularVelocityBody = omega;

    // 3. Quaternion kinematics: dQ/dt = 0.5 * Q * quat(omega, 0)
    simd_quatf omegaQuat = simd_quaternion(omega.x, omega.y, omega.z, 0.0f);
    simd_quatf dq        = simd_mul(body->orientation, omegaQuat);
    simd_quatf nextQ;
    nextQ.vector         = body->orientation.vector + (0.5f * dt) * dq.vector;
    body->orientation    = aero_normalize_quat_safe(nextQ);
}
