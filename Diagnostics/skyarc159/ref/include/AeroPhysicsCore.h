#ifndef AERO_PHYSICS_CORE_H
#define AERO_PHYSICS_CORE_H

#include <stdbool.h>
#include <stdint.h>
#include "arc_vectors.h"

#ifdef __cplusplus
extern "C" {
#endif

// ============================================================================
// AeroPhysicsCore — Standalone Aerodynamics, Gas-Turbine Propulsion &
// Variable-Mass 6-DoF Rigid-Body Framework (C17 + SIMD)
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
#define AERO_MAX_FUEL_TANKS     4

// ----------------------------------------------------------------------------
// 1. Extended Multi-Layer ISA Atmosphere (0 - 47 km) & Compressible Air Data
// ----------------------------------------------------------------------------
typedef struct __attribute__((aligned(16))) {
    float       temperatureK;          // Static ambient air temperature T0 (K)
    float       pressurePa;            // Static ambient air pressure P0 (Pa)
    float       densityKgM3;           // Ambient air density rho0 (kg / m^3)
    float       speedOfSoundMps;       // Local acoustic speed a0 (m / s)
    float       densityRatioSigma;     // rho0 / 1.2250
    float       pressureRatioDelta;    // P0 / 101325.0
    float       tempRatioTheta;        // T0 / 288.15
    float       dynamicViscosityPaS;   // Sutherland's law dynamic viscosity mu (Pa*s)
    simd_float3 windVelocityWorld;     // Ambient wind vector in world space (m/s)
    bool        skySectionFlow;
} AeroAtmosphereState;

AeroAtmosphereState aero_atmosphere_isa(float altitudeMetersMSL, simd_float3 windWorld);
AeroAtmosphereState aero_atmosphere_isa_with_offset(float altitudeMetersMSL, float isaTempOffsetK, simd_float3 windWorld);

// Compressible Rayleigh / Saint-Venant Pitot-Static Calibrated Airspeed (m/s) from Mach & static pressure
float aero_airdata_calibrated_airspeed_mps(float machNumber, float staticPressurePa);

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
    AeroIntegratorRK4             = 1  // 4th-order Runge-Kutta for high-G / high-Mach fidelity
} AeroIntegratorType;

typedef struct __attribute__((aligned(16))) {
    float       massKg;
    simd_float3 inertiaBody;          // Principal moments (Ixx_pitch, Iyy_yaw, Izz_roll) kg*m^2
    simd_float3 invInertiaBody;       // Precomputed (1/Ixx, 1/Iyy, 1/Izz)
    simd_float3 centerOfMassBody;     // Dynamic Center of Gravity offset in body frame (m)

    simd_float3 positionWorld;        // World datum/CG position (m)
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
// 3. Panel / Airfoil Surface Element Model (Compressibility & Ground Effect)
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
    float clSlopePerRad;        // Incompressible linear lift slope dCL/dAlpha (/rad)
    float clZeroAlpha;          // Camber lift at zero AoA
    float clMax;                // Peak pre-stall CL magnitude
    float stallAlphaRad;        // Critical stall AoA (rad)
    float cd0Subsonic;          // Zero-lift parasitic skin-friction drag
    float transonicWaveDrag;    // Wave-drag peak near Mach 1.04
    float controlEffectiveness; // Effective dAlpha per radian of flap/surface deflection
    float sweepAngleRad;        // Quarter-chord sweep angle for Prandtl-Glauert compressibility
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

simd_float3 aero_surface_evaluate_force_detailed(
    AeroSurfaceElement *surface,
    const AeroRigidBody *body,
    const AeroAtmosphereState *atmo,
    float machNumber,
    float airbrakeNormalized,
    float groundEffectDragFactor,
    float groundEffectLiftBoost
);

// ----------------------------------------------------------------------------
// 4. Dual-Spool Low-Bypass Turbofan Thermodynamics (F119 FADEC + 2D TVC)
// ----------------------------------------------------------------------------
typedef struct __attribute__((aligned(16))) {
    simd_float3 localNozzlePos;        // Nozzle pivot in body frame (m, aft = +Z)
    simd_float3 nominalThrustDirBody;  // Forward reaction force vector (0, 0, -1)
    float       maxDryThrustSL_N;      // Sea-level static 100% Military Dry thrust (N)
    float       maxAfterburnerSL_N;    // Sea-level static extra Afterburner thrust (N)
    float       designAirMassFlowKgS;  // Sea-level static 100% MIL air mass flow (kg/s, ~148 kg/s)
    float       spoolRatePerSec;       // Nominal FADEC spool response rate (1/s)
    float       maxPitchVectorRad;     // Max TVC pitch angle (0.349 rad = 20 deg)
    float       maxYawVectorRad;       // Max TVC yaw angle
    float       tsfcDryBaseKgNs;       // Reference dry TSFC (kg / (N*s), ~2.20e-5)
    float       tsfcAfterburnerKgNs;   // Full AB TSFC (kg / (N*s), ~6.10e-5)

    // Dual-spool FADEC & thermodynamic runtime telemetry
    float       currentSpool;          // Normalized dry thrust demand state [0, 1] (0 = idle, 1 = MIL)
    float       afterburnerRatio;      // Active 5-zone afterburner stage [0, 1]
    float       n1FanPct;              // Low-pressure fan rotor speed (0..104 %)
    float       n2CorePct;             // High-pressure core rotor speed (0..101 %)
    float       egtCelsius;            // Turbine Exhaust Gas Temperature (deg C)
    float       inletRecoveryEta;      // Total pressure recovery eta_r(Mach, AoA, Beta) [0..1]
    float       airMassFlowKgS;        // Instantaneous swallowed air mass flow m_dot_air (kg/s)
    float       grossThrustN;          // Nozzle gross momentum + pressure thrust F_g (N)
    float       ramDragN;              // Inlet momentum ram drag m_dot_air * V_0 (N)
    float       currentThrustN;        // Net installed thrust F_net = F_g - F_ram (can be < 0 when windmilling!)
    float       fuelFlowKgS;           // Instantaneous JP-8 fuel consumption rate (kg/s)
    float       instantTSFC;           // Effective TSFC (kg / (N*s))
    float       nozzlePitchRad;        // Deflection angle (+ = pitch nose UP)
    float       nozzleYawRad;
    bool        flamedOut;             // True when starved of fuel
    simd_float3 lastThrustForceBody;
} AeroThruster;

// ----------------------------------------------------------------------------
// 5. Distributed Multi-Tank Fuel System & Parallel-Axis Mass/CG/Inertia Model
// ----------------------------------------------------------------------------
typedef struct __attribute__((aligned(16))) {
    simd_float3 localCentroidBody;     // Tank geometric center relative to datum (m)
    simd_float3 halfExtentsM;          // Approximate tank half-dimensions (dx, dy, dz) for local inertia
    float       capacityKg;            // Max usable JP-8 mass (kg)
    float       currentFuelKg;         // Current remaining fuel mass (kg)
    float       burnPriority;          // Higher priority tanks feed first (e.g. wing tanks -> fuselage)
} AeroFuelTank;

typedef struct __attribute__((aligned(16))) {
    float        emptyMassKg;          // Operating Empty Weight (OEW: 19,700 kg for F-22A)
    simd_float3  emptyInertiaBody;     // Empty airframe principal inertia (Ixx, Iyy, Izz) kg*m^2
    simd_float3  emptyCGBody;          // Empty airframe CG in body coordinates (m)
    float        payloadMassKg;        // Fixed internal payload / stores mass (kg)
    simd_float3  payloadPosBody;       // Payload centroid in body coordinates (m)
    float        designMaxGWeightKg;   // Max gross weight rated for full +9.0G (~24,800 kg)
    float        maxFuelCapacityKg;    // Cached sum of all tank capacities (8,200 kg)
    float        totalFuelKg;          // Cached sum of remaining fuel across tanks (kg)
    bool         unlimitedFuel;        // Training override (default false: authentic fuel burn!)
    bool         fuelStarved;          // True when usable fuel == 0 or prolonged inverted starvation
    float        negativeGStarveTimerS;// Inverted collector tank accumulator timer (s)

    uint32_t     tankCount;
    AeroFuelTank tanks[AERO_MAX_FUEL_TANKS];
} AeroMassAndFuelSystem;

// ----------------------------------------------------------------------------
// 6. Tricycle Spring-Damper Landing Gear
// ----------------------------------------------------------------------------
typedef struct __attribute__((aligned(16))) {
    simd_float3 localMountPos;         // Top strut attachment in body frame (m)
    float       strutLengthM;          // Uncompressed strut + wheel radius (m)
    float       springStiffnessNpm;    // Suspension stiffness k (N/m)
    float       damperNsPm;            // Shock damper c (N*s/m)
    float       rollingFriction;       // Base rolling mu (~0.018)
    float       brakeFriction;         // Braking mu (~0.68)
    float       lateralGrip;           // Cornering tire mu (~0.85)
    float       maxSteerRad;           // Nosewheel steering limit (0 for main gears)

    bool        onGround;
    float       compressionM;
    simd_float3 lastContactForceWorld;
    bool progressiveContact;
} AeroLandingGear;

// ----------------------------------------------------------------------------
// 7. Complete Modular Aircraft Rig, Auto-Throttle/FBW & Flight Telemetry
// ----------------------------------------------------------------------------
typedef struct __attribute__((aligned(16))) {
    float pitchStick;      // [-1, +1] +1 = pull stick back (nose up)
    float rollStick;       // [-1, +1] +1 = roll right wing down
    float yawPedal;        // [-1, +1] +1 = yaw nose right
    float throttle;        // [0, 1]   0 = Idle, 0..0.80 = Dry MIL, 0.805..1.0 = 5-Zone Afterburner
    float airbrake;        // [0, 1]
    float wheelBrake;      // [0, 1]
    bool  gearDown;        // Landing gear deployed
} AeroControlInputs;

typedef struct __attribute__((aligned(16))) {
    bool  enabled;              // true = Digital FBW SAS + weight-scaled G-limiter, false = direct stick!
    bool  autoThrottleEnabled;  // FADEC Auto-Throttle (holds targetAirspeedKnots or targetMach)
    float targetIASDesignKnots; // Target IAS/CAS when auto-throttle active (< Mach 0.9)
    float targetMachNumber;     // Target Mach when auto-throttle active (>= Mach 0.9, or > 0 override)
    float maxPositiveG;         // Design +9.0 G (auto-scaled down when overweight > designMaxGWeightKg)
    float maxNegativeG;         // Design -3.0 G
    float maxAlphaProtectRad;   // ~0.785 rad (45 deg)
    float pitchRateGain;
    float rollRateGain;
    float yawDampingGain;
} AeroSASConfig;

typedef struct __attribute__((aligned(16))) {
    // Airdata & Kinematics
    float trueAirspeedMps;
    float indicatedAirspeedKnots;   // Equivalent Airspeed (EAS) in knots
    float calibratedAirspeedKnots;  // Compressible pitot-static CAS in knots
    float machNumber;
    float alphaRad;
    float betaRad;
    float gLoadNormal;
    float structuralGLimitPos;      // Current gross-weight-limited max positive G
    float altitudeMSL;
    float altitudeAGL;
    float airDensityKgM3;
    float dynamicPressurePa;
    float totalTempKelvin;          // Stagnation total temperature T_t0 (K)
    float pitchDeg;
    float rollDeg;
    float headingDeg;
    float groundEffectFactor;       // [0..1] induced-drag reduction factor (< 1 near ground)

    // Forces & Energy Performance
    float totalThrustN;             // Net installed thrust (Gross - Ram Drag)
    float grossThrustN;             // Nozzle gross thrust before ram drag
    float ramDragN;                 // Inlet momentum ram drag
    float totalDragN;
    float totalLiftN;
    float thrustToWeightRatio;      // T_net / (m_gross * g)
    float specificExcessPowerMps;   // Ps = (T_net - D) * V / (m_gross * g) in m/s

    // Dual-Spool Engine, Fuel & Dynamic Mass Balance
    float effectiveThrottle;        // Commanded PLA (from pilot or FADEC Auto-Throttle)
    float afterburnerRatio;
    float avgN1FanPct;
    float avgN2CorePct;
    float avgEGTCelsius;
    float inletRecoveryEta;
    float grossMassKg;              // Live aircraft total mass (OEW + payload + remaining fuel)
    float fuelRemainingKg;          // Remaining internal JP-8 (kg)
    float fuelFraction;             // [0..1] remaining internal fuel fraction
    float totalFuelFlowKgS;         // Combined twin-engine fuel burn (kg/s)
    float enduranceMinutes;         // Estimated minutes remaining at current fuel flow
    float cgLongitudinalM;          // Current CG Z-offset in body frame (m)

    bool  isSupercruising;
    bool  weightOnWheels;
    bool  enginesFlamedOut;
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
    AeroRigidBody         body;
    AeroIntegratorType    integrator;
    AeroSASConfig         sas;
    AeroMassAndFuelSystem massFuel;
    float                 isaTempOffsetK; // Standard day = 0.0 K; hot desert day = +15.0 K

    uint32_t              surfaceCount;
    AeroSurfaceElement    surfaces[AERO_MAX_SURFACES];

    uint32_t              thrusterCount;
    AeroThruster          thrusters[AERO_MAX_THRUSTERS];

    uint32_t              gearCount;
    AeroLandingGear       gears[AERO_MAX_LANDING_GEARS];
    float                 gearDeployRatio;

    float                 actuatedPitch;
    float                 actuatedRoll;
    float                 actuatedYaw;
    float                 actuatedAirbrake;
    float                 autoThrottleIntegrator;

    simd_float3           ambientWindWorld;
    AeroFlightTelemetry   telemetry;
    AeroVisualRigState    visualRig;
    unsigned skyProfile; // 0 recorded, 1 SIM, 2 ARCADE+
    float skyHumidity;
    unsigned skyStarterTick;
} AeroAircraftModel;

// 64-byte cache-aligned allocation helpers
AeroAircraftModel *aero_aircraft_create_f22(float initialAltitudeMSL, float initialMach);
void               aero_aircraft_destroy(AeroAircraftModel *ac);

void aero_aircraft_init_f22(AeroAircraftModel *ac, float initialAltitudeMSL, float initialMach);
void aero_aircraft_reset_flight(AeroAircraftModel *ac, simd_float3 posWorld, float headingDeg, float machNumber, bool onRunway);

// Dynamic fuel & payload configuration (recomputes total mass, 3D CG & parallel-axis inertia tensor!)
void aero_aircraft_set_fuel_fraction(AeroAircraftModel *ac, float fuelFraction01);
void aero_aircraft_set_payload_mass(AeroAircraftModel *ac, float payloadMassKg);
void aero_aircraft_recompute_mass_properties(AeroAircraftModel *ac);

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

// Propulsion test-stand static/in-flight evaluation without mutating aircraft state
void aero_aircraft_engine_test_stand_eval(
    const AeroAircraftModel *ac,
    float altitudeMSL,
    float machNumber,
    float throttlePLA,
    float *outGrossThrustN,
    float *outRamDragN,
    float *outNetThrustN,
    float *outFuelFlowKgS
);

#ifdef __cplusplus
}
#endif

#endif /* AERO_PHYSICS_CORE_H */
