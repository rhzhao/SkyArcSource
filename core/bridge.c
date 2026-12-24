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
static float state[48];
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
    return state;
}
API(reset) void reset(float x,float y,float z,float hdg,float mach,int grounded){
    aero_aircraft_init_f22(&model,y,mach);
    aero_aircraft_reset_flight(&model,simd_make_float3(x,y,z),hdg,mach,grounded);
    snapshot();
}
API(soundSpeed) float soundSpeed(float height){
    return aero_atmosphere_isa(height,simd_make_float3(0,0,0)).speedOfSoundMps;
}
API(setBody) void setBody(void){
    for(int i=0;i<3;i++){
        model.body.positionWorld[i]=state[i];
        model.body.velocityWorld[i]=state[3+i];
        model.body.angularVelocityBody[i]=state[6+i];
    }
    model.body.orientation=simd_quaternion(state[9],state[10],state[11],state[12]);
    model.gearDeployRatio=state[13];
    for(int i=0;i<2;i++)model.thrusters[i].currentSpool=state[14];
}
API(step) void step(float pitch,float roll,float yaw,float throttle,float airbrake,float brake,int down,int assist,float h) {
    const AeroControlInputs controls={pitch,roll,yaw,throttle,airbrake,brake,down};
    model.sas.enabled=assist;
    aero_aircraft_step(&model,&controls,h,contact,0);
    snapshot();
}
// Inspect the same atmosphere and aggregate panel response used by the game.
API(density) float density(float height){
    return aero_atmosphere_isa(height,simd_make_float3(0,0,0)).densityKgM3;
}
API(lift) float lift(float alpha){
    float f=0;
    AeroAircraftModel copy=model;
    aero_aircraft_wind_tunnel_eval(&copy,2500,.6f,alpha,0,&f,NULL,NULL);
    return f;
}
