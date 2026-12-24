// This file is the SkyArc game boundary. Each wasm instance owns its model.
// No Apple struct layout or padding is exposed to JavaScript.
#include "AeroPhysicsCore.h"
#include <math.h>
#ifdef __wasm__
#define API(name) __attribute__((export_name(#name)))
extern float terrain(float x,float z) __attribute__((import_module("env"),import_name("terrain")));
#else
#define API(name)
extern float terrain(float x,float z);
#endif
static AeroAircraftModel model;
static float trimLoad;
static int tracking;
// Indices 0..42 keep their old ABI. JS uses a single typed view per aircraft.
static float state[76];
API(snapshotSize) int snapshotSize(void) { return sizeof(state)/sizeof(*state); }
static void contact(float x,float z,void *ctx,float *height,simd_float3 *normal) {
    (void)ctx;
    *height=terrain(x,z);
    // Landable surfaces are horizontal. A separate terrain test handles hills.
    *normal=simd_make_float3(0,1,0);
}
API(snapshot) float *snapshot(void) {
    const AeroRigidBody *b=&model.body;
    for(int i=0;i<3;i++){
        state[i]=b->positionWorld[i];
        state[3+i]=b->velocityWorld[i];
        state[6+i]=b->angularVelocityBody[i];
        state[28+i]=model.gears[i].compressionM;
        state[31+i]=model.gears[i].onGround;
    }
    for(int i=0;i<4;i++)state[9+i]=b->orientation.vector[i];
    state[13]=model.gearDeployRatio;
    state[14]=model.thrusters[0].currentSpool;
    state[15]=model.telemetry.afterburnerRatio;
    state[16]=model.telemetry.machNumber;
    state[17]=model.telemetry.gLoadNormal;
    state[18]=model.telemetry.alphaRad;
    state[19]=model.telemetry.betaRad;
    state[20]=model.telemetry.totalDragN;
    state[21]=model.surfaces[0].lastTotalForceBody.y;
    state[22]=model.surfaces[1].lastTotalForceBody.y;
    state[23]=model.actuatedPitch;
    state[24]=model.actuatedRoll;
    state[25]=model.actuatedYaw;
    state[26]=model.actuatedAirbrake;
    state[27]=model.telemetry.weightOnWheels;
    state[34]=model.telemetry.trueAirspeedMps;
    state[35]=model.telemetry.totalThrustN;
    state[36]=model.telemetry.totalLiftN;
    for(int i=0;i<6;i++)state[37+i]=model.surfaces[i].currentDeflectionRad;
    const AeroFlightTelemetry *t=&model.telemetry;
    const AeroMassAndFuelSystem *fuel=&model.massFuel;
    state[43]=t->calibratedAirspeedKnots;
    state[44]=t->indicatedAirspeedKnots;
    state[45]=t->groundEffectFactor;
    state[46]=t->structuralGLimitPos;
    state[47]=t->effectiveThrottle;
    state[48]=t->avgN1FanPct;
    state[49]=t->avgN2CorePct;
    state[50]=t->avgEGTCelsius;
    state[51]=t->grossThrustN;
    state[52]=t->ramDragN;
    state[53]=t->totalFuelFlowKgS;
    state[54]=fuel->totalFuelKg;
    state[55]=fuel->maxFuelCapacityKg;
    state[56]=b->massKg;
    state[57]=t->specificExcessPowerMps;
    state[58]=t->thrustToWeightRatio;
    state[59]=t->enginesFlamedOut;
    state[60]=fuel->fuelStarved;
    state[61]=t->airDensityKgM3;
    state[62]=t->dynamicPressurePa;
    state[63]=model.sas.autoThrottleEnabled;
    state[64]=model.sas.targetIASDesignKnots;
    state[65]=model.sas.targetMachNumber;
    for (int i=0;i<4;i++)state[66+i]=fuel->tanks[i].currentFuelKg;
    for (int i=0;i<3;i++){
        state[70+i]=b->centerOfMassBody[i];
        state[73+i]=b->inertiaBody[i];
    }
    return state;
}
API(reset) void reset(float x,float y,float z,float hdg,float mach,int grounded){
    tracking=0;
    aero_aircraft_init_f22(&model,y,mach);
    aero_aircraft_reset_flight(&model,simd_make_float3(x,y,z),hdg,mach,grounded);
    snapshot();
}
// Preserve the preset across retries, but reset consumption and speed hold.
API(launch) void launch(float x,float y,float z,float hdg,float speed,int grounded,float fraction,float offset){
    float mach=speed/aero_atmosphere_isa_with_offset(y,offset,simd_make_float3(0,0,0)).speedOfSoundMps;
    tracking=0;
    aero_aircraft_init_f22(&model,y,mach);
    model.isaTempOffsetK=offset;
    aero_aircraft_set_fuel_fraction(&model,fraction);
    aero_aircraft_reset_flight(&model,simd_make_float3(x,y,z),hdg,mach,grounded);
    snapshot();
}
API(fuelLoad) void fuelLoad(float fraction){
    aero_aircraft_set_fuel_fraction(&model,fraction);
    snapshot();
}
API(speedHold) void speedHold(int enabled){
    model.sas.autoThrottleEnabled=enabled!=0;
    if (enabled){
        model.sas.targetIASDesignKnots=fmaxf(145.f,model.telemetry.calibratedAirspeedKnots);
        model.sas.targetMachNumber=fmaxf(.35f,model.telemetry.machNumber);
    }
    model.autoThrottleIntegrator=0.f;
    snapshot();
}
API(setTemperature) void setTemperature(float offset){
    tracking=0;
    model.isaTempOffsetK=offset;
}
API(soundSpeed) float soundSpeed(float height){
    return aero_atmosphere_isa_with_offset(height,model.isaTempOffsetK,simd_make_float3(0,0,0)).speedOfSoundMps;
}
API(setMotion) void setMotion(void){
    for(int i=0;i<3;i++){
        model.body.positionWorld[i]=state[i];
        model.body.velocityWorld[i]=state[3+i];
        model.body.angularVelocityBody[i]=state[6+i];
    }
    model.body.orientation=simd_quaternion(state[9],state[10],state[11],state[12]);
}
API(setBody) void setBody(void){
    tracking=0;
    setMotion();
    model.gearDeployRatio=state[13];
    for(int i=0;i<2;i++)model.thrusters[i].currentSpool=state[14];
}
API(step) void step(float pitch,float roll,float yaw,float throttle,float airbrake,float brake,int down,int assist,float h,int smoothTrim) {
    const AeroControlInputs controls={pitch,roll,yaw,throttle,airbrake,brake,down};
    model.sas.enabled=assist;
    // SkyArc-only: the original neutral-stick loop can oscillate at high
    // dynamic pressure. Filter its previous sample only during neutral trim.
    // A step replaces the sample with the actual force result for the HUD.
    AeroFlightTelemetry *t=&model.telemetry;
    if(smoothTrim && assist && fabsf(pitch)<=.02f && !t->weightOnWheels){
        if(!tracking)trimLoad=t->gLoadNormal;
        tracking=1;
        trimLoad+=(t->gLoadNormal-trimLoad)*(h/(.085f+h));
        float u=fmaxf(0.f,fminf(1.f,(t->dynamicPressurePa-43500.f)/11500.f));
        t->gLoadNormal+=(trimLoad-t->gLoadNormal)*u*u*(3.f-2.f*u);
    }else tracking=0;
    aero_aircraft_step(&model,&controls,h,contact,0);
    snapshot();
}
// Inspect the same atmosphere and aggregate panel response used by the game.
API(density) float density(float height){
    return aero_atmosphere_isa_with_offset(height,model.isaTempOffsetK,simd_make_float3(0,0,0)).densityKgM3;
}
API(lift) float lift(float alpha){
    float f=0;
    AeroAircraftModel copy=model;
    aero_aircraft_wind_tunnel_eval(&copy,2500,.6f,alpha,0,&f,NULL,NULL);
    return f;
}
