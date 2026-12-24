#ifndef AERO_PHYSICS_CORE_H
#define AERO_PHYSICS_CORE_H

#include <stdbool.h>
#include <stdint.h>
#include <simd/simd.h>

#ifdef __cplusplus
extern "C" {
#endif

// ============================================================================
// AeroPhysicsCore — Standalone Simple Aerodynamics & 6-DoF Rigid-Body Framework
// Zero external dependencies (no rendering, no combat/radar coupling).
//
// Right-Handed Body Coordinate Convention (SI Units: m, kg, s, N, rad):
//   +X = Right Wing
//   +Y = Dorsal / Canopy Up
//   -Z = Nose Forward (+Z = Tail Aft)
// ============================================================================

static const float AERO_DEFAULT_DT       = 1.0f / 120.0f;
static const float AERO_STANDARD_GRAVITY = 9.80665f;

#define AERO_MAX_SURFACES      12
#define AERO_MAX_THRUSTERS      4
#define AERO_MAX_LANDING_GEARS  4

// ----------------------------------------------------------------------------
// 1. Standard Atmosphere (ISA) & Terrain Contact Callback
// ----------------------------------------------------------------------------
typedef struct __attribute__((aligned(16))) {
    float       temperatureK;       // Kelvin
    float       pressurePa;         // Pascals
    float       densityKgM3;        // kg / m^3
    float       speedOfSoundMps;    // m / s
    simd_float3 windVelocityWorld;  // Ambient air velocity in world space (m/s)
} AeroAtmosphereState;

AeroAtmosphereState aero_atmosphere_isa(float altitudeMetersMSL, simd_float3 windWorld);

// Optional ground query callback (pass NULL for flat sea-level ground at Y = 0)
typedef void (*AeroGroundQueryFn)(
    float worldX,
    float worldZ,
    void *userContext,
    float *outGroundHeightY,
    simd_float3 *outGroundNormal
);

// ----------------------------------------------------------------------------
// 2. General 6-DoF Rigid Body & Force-at-Point (r x F) Mechanics
// ----------------------------------------------------------------------------
typedef enum : uint32_t {
    AeroIntegratorSymplecticEuler = 0, // Fast 1-step semi-implicit symplectic Euler
    AeroIntegratorRK4             = 1  // 4th-order Runge-Kutta for high-G / high-Mach stability
} AeroIntegratorType;

typedef struct __attribute__((aligned(16))) {
    float       massKg;
    simd_float3 inertiaBody;          // Principal moments (Ixx_pitch, Iyy_yaw, Izz_roll) kg*m^2
    simd_float3 invInertiaBody;       // Precomputed (1/Ixx, 1/Iyy, 1/Izz)
    simd_float3 centerOfMassBody;     // Center of Gravity offset in body frame (m)

    simd_float3 positionWorld;        // World CG position (m)
    simd_float3 velocityWorld;        // World CG linear velocity (m/s)
    simd_quatf  orientation;          // Unit quaternion rotating Body -> World
    simd_float3 angularVelocityBody;  // Body angular rates (rad/s: x=pitch, y=yaw, z=roll)

    simd_float3 accumulatedForceWorld;
    simd_float3 accumulatedTorqueBody;
    simd_float3 lastNonGravForceBody; // Sum of non-gravitational forces in body frame (for proper G-load)
} AeroRigidBody;

void aero_body_init(
    AeroRigidBody *body,
    float massKg,
    simd_float3 inertiaBody,
    simd_float3 initialPosWorld,
    simd_float3 initialVelWorld,
    simd_quatf initialOrientation
);

void        aero_body_set_mass(AeroRigidBody *body, float massKg, simd_float3 inertiaBody);
void        aero_body_clear_forces(AeroRigidBody *body);
void        aero_body_add_force_world(AeroRigidBody *body, simd_float3 forceWorld);
void        aero_body_add_force_body(AeroRigidBody *body, simd_float3 forceBody);
void        aero_body_add_torque_body(AeroRigidBody *body, simd_float3 torqueBody);

// Applies body-frame force at `localPointBody` and automatically accumulates torque (r - r_CG) x F
void        aero_body_add_force_at_local_point(AeroRigidBody *body, simd_float3 forceBody, simd_float3 localPointBody);

// Relative velocity of a body-fixed point moving through the air mass, expressed in body coordinates
simd_float3 aero_body_air_velocity_at_local_point(const AeroRigidBody *body, simd_float3 localPointBody, simd_float3 windWorld);

void        aero_body_integrate_symplectic_euler(AeroRigidBody *body, float dt, bool applyGravity);

// ----------------------------------------------------------------------------
// 3. Simple Panel / Airfoil Surface Element Model
// ----------------------------------------------------------------------------
typedef enum : uint32_t {
    AeroSurfaceRoleLeftWing           = 0,
    AeroSurfaceRoleRightWing          = 1,
    AeroSurfaceRoleLeftStabilator     = 2,
    AeroSurfaceRoleRightStabilator    = 3,
    AeroSurfaceRoleLeftVerticalTail   = 4,
    AeroSurfaceRoleRightVerticalTail  = 5,
    AeroSurfaceRoleFuselageLiftBody   = 6,
    AeroSurfaceRoleFuselageSideBody   = 7,
    AeroSurfaceRoleAuxiliary          = 8
} AeroSurfaceRole;

typedef struct __attribute__((aligned(16))) {
    float clSlopePerRad;        // Linear lift slope dCL/dAlpha (e.g. 3.6 - 5.2 /rad)
    float clZeroAlpha;          // Camber lift at zero AoA
    float clMax;                // Peak pre-stall CL magnitude
    float stallAlphaRad;        // Critical stall AoA (rad)
    float cd0Subsonic;          // Zero-lift parasitic skin-friction drag
    float transonicWaveDrag;    // Wave-drag peak near Mach 1.04
    float controlEffectiveness; // Effective dAlpha per radian of flap/surface deflection
} AeroAirfoilProfile;

typedef struct __attribute__((aligned(16))) {
    AeroSurfaceRole    role;
    simd_float3        localPosition;     // Aerodynamic center in body frame (m)
    simd_float3        chordForwardBody;  // Unit vector pointing toward leading edge (typically 0, 0, -1)
    simd_float3        liftNormalBody;    // Unit vector perpendicular to panel (+lift normal)
    float              areaM2;            // Planform area S (m^2)
    float              aspectRatio;       // Effective aspect ratio AR
    float              oswaldEfficiency;  // Span efficiency e
    AeroAirfoilProfile profile;

    // Control mixing gains (radians of surface deflection per [-1, +1] actuator command)
    float              pitchMixRad;
    float              rollMixRad;
    float              yawMixRad;
    float              brakeDragCd;       // Additional drag CD when speedbrake/rudder-flare deploys

    // Runtime state & live telemetry (used for 3D articulated control surfaces & 3D force arrows!)
    float              currentDeflectionRad;
    float              lastLocalAlphaRad;
    float              lastDynamicPressurePa;
    float              lastStallFraction; // [0, 1] 0 = attached flow, 1 = post-stall flat-plate regime
    simd_float3        lastLiftForceBody;
    simd_float3        lastDragForceBody;
    simd_float3        lastTotalForceBody;
} AeroSurfaceElement;

simd_float3 aero_surface_evaluate_force(
    AeroSurfaceElement *surface,
    const AeroRigidBody *body,
    const AeroAtmosphereState *atmo,
    float machNumber,
    float airbrakeNormalized
);

// ----------------------------------------------------------------------------
// 4. Propulsion (Twin Turbofan + 2D/3D Thrust Vectoring) & Tricycle Landing Gear
// ----------------------------------------------------------------------------
typedef struct __attribute__((aligned(16))) {
    simd_float3 localNozzlePos;        // Nozzle pivot in body frame (m, aft = +Z)
    simd_float3 nominalThrustDirBody;  // Forward reaction force vector (0, 0, -1)
    float       maxDryThrustSL_N;      // Sea-level 100% Military Dry thrust (N)
    float       maxAfterburnerSL_N;    // Sea-level extra Afterburner thrust (N)
    float       spoolRatePerSec;       // Engine FADEC response rate (1/s)
    float       maxPitchVectorRad;     // Max TVC pitch angle (0.349 rad = 20 deg)
    float       maxYawVectorRad;       // Max TVC yaw angle

    float       currentSpool;          // [0, 1]
    float       afterburnerRatio;      // [0, 1]
    float       nozzlePitchRad;        // Deflection angle (+ = pitch nose UP)
    float       nozzleYawRad;
    float       currentThrustN;
    simd_float3 lastThrustForceBody;
} AeroThruster;

typedef struct __attribute__((aligned(16))) {
    simd_float3 localMountPos;         // Top strut attachment in body frame (m)
    float       strutLengthM;          // Uncompressed strut + wheel radius (m)
    float       springStiffnessNpm;    // Suspension stiffness k (N/m)
    float       damperNsPm;            // Shock damper c (N*s/m)
    float       rollingFriction;       // Base rolling mu (~0.02)
    float       brakeFriction;         // Braking mu (~0.68)
    float       lateralGrip;           // Cornering tire mu (~0.85)
    float       maxSteerRad;           // Nosewheel steering limit (0 for main gears)

    bool        onGround;
    float       compressionM;
    simd_float3 lastContactForceWorld;
} AeroLandingGear;

// ----------------------------------------------------------------------------
// 5. Complete Modular Aircraft Rig + Optional FBW/SAS + Wind-Tunnel API
// ----------------------------------------------------------------------------
typedef struct __attribute__((aligned(16))) {
    float pitchStick;      // [-1, +1] +1 = pull stick back (nose up)
    float rollStick;       // [-1, +1] +1 = roll right wing down
    float yawPedal;        // [-1, +1] +1 = yaw nose right
    float throttle;        // [0, 1]   0..0.80 = Military Dry, 0.80..1.0 = Afterburner
    float airbrake;        // [0, 1]
    float wheelBrake;      // [0, 1]
    bool  gearDown;        // Landing gear deployed
} AeroControlInputs;

typedef struct __attribute__((aligned(16))) {
    bool  enabled;              // true = Digital FBW SAS + G-limiter, false = direct stick!
    float maxPositiveG;         // +9.0 G
    float maxNegativeG;         // -3.0 G
    float maxAlphaProtectRad;   // ~0.78 rad (45 deg)
    float pitchRateGain;
    float rollRateGain;
    float yawDampingGain;
} AeroSASConfig;

typedef struct __attribute__((aligned(16))) {
    float trueAirspeedMps;
    float indicatedAirspeedKnots;
    float machNumber;
    float alphaRad;
    float betaRad;
    float gLoadNormal;
    float altitudeMSL;
    float altitudeAGL;
    float pitchDeg;
    float rollDeg;
    float headingDeg;
    float totalThrustN;
    float totalDragN;
    float totalLiftN;
    float afterburnerRatio;
    bool  isSupercruising;
    bool  weightOnWheels;
} AeroFlightTelemetry;

// Articulated visual rig angles exported cleanly for high-precision PBR 3D meshes
typedef struct __attribute__((aligned(16))) {
    float leftFlaperonRad;
    float rightFlaperonRad;
    float leftStabilatorRad;
    float rightStabilatorRad;
    float leftRudderRad;
    float rightRudderRad;
    float leftNozzlePitchRad;
    float rightNozzlePitchRad;
    float gearDeployRatio;      // 0 = retracted flush, 1 = down & locked
    float canopyOpenRatio;      // 0 = closed, 1 = open
    float weaponBayOpenRatio;   // Reserved for future combat port
} AeroVisualRigState;

typedef struct __attribute__((aligned(16))) {
    AeroRigidBody       body;
    AeroIntegratorType  integrator;
    AeroSASConfig       sas;

    uint32_t            surfaceCount;
    AeroSurfaceElement  surfaces[AERO_MAX_SURFACES];

    uint32_t            thrusterCount;
    AeroThruster        thrusters[AERO_MAX_THRUSTERS];

    uint32_t            gearCount;
    AeroLandingGear     gears[AERO_MAX_LANDING_GEARS];
    float               gearDeployRatio;

    float               actuatedPitch;
    float               actuatedRoll;
    float               actuatedYaw;
    float               actuatedAirbrake;

    simd_float3         ambientWindWorld;
    AeroFlightTelemetry telemetry;
    AeroVisualRigState  visualRig;
} AeroAircraftModel;

// 64-byte cache-aligned allocation helpers
AeroAircraftModel *aero_aircraft_create_f22(float initialAltitudeMSL, float initialMach);
void               aero_aircraft_destroy(AeroAircraftModel *ac);

void aero_aircraft_init_f22(AeroAircraftModel *ac, float initialAltitudeMSL, float initialMach);
void aero_aircraft_reset_flight(AeroAircraftModel *ac, simd_float3 posWorld, float headingDeg, float machNumber, bool onRunway);

// Advance standalone physics by `dt` seconds
void aero_aircraft_step(
    AeroAircraftModel *ac,
    const AeroControlInputs *inputs,
    float dt,
    AeroGroundQueryFn groundFn,
    void *groundContext
);

// Virtual wind-tunnel static evaluation at fixed (altitude, Mach, AoA, pitchCmd) without advancing state
void aero_aircraft_wind_tunnel_eval(
    AeroAircraftModel *ac,
    float altitudeMSL,
    float machNumber,
    float alphaRad,
    float pitchCmd,
    float *outLiftN,
    float *outDragN,
    float *outPitchMomentNm
);

#ifdef __cplusplus
}
#endif

#endif /* AERO_PHYSICS_CORE_H */
