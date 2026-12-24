// Snapshot order and neutral-stick filter follow SkyArcWeb 0.7.4 core/bridge.c.
// Each aircraft, including its filter history, is independent.
#include "sky_bridge.h"
#include "AeroPhysicsCore.h"
#include "airmass.h"
#include <math.h>
#include <stdlib.h>

_Static_assert(sizeof(float)==4 && sizeof(SkyLaunch)==36 && sizeof(SkyControls)==36, "ABI layout");
_Static_assert(offsetof(SkyLaunch,grounded)==32 && offsetof(SkyControls,gear)==24, "ABI offsets");

struct SkyAero {
    AeroAircraftModel model;
    SkyHeight query;
    float ground_y, trim_load;
    int tracking;
};
int sky_check_abi(uint32_t version, size_t ls, size_t cs, size_t la, size_t ca, size_t channels) {
    return version==SKY_ABI_VERSION && ls==sizeof(SkyLaunch) && cs==sizeof(SkyControls)
        && la==_Alignof(SkyLaunch) && ca==_Alignof(SkyControls) && channels==SKY_CHANNELS;
}
static void contact(float x, float z, void *ctx, float *height, simd_float3 *normal) {
    const SkyAero *p=ctx;
    *height=p->query?p->query(x,z):p->ground_y;
    *normal=simd_make_float3(0,1,0);
    if (!isfinite(*height)) { *height = p->ground_y; return; }
    if(p->query && p->model.skyProfile && p->model.body.positionWorld.y-*height<12.f){
        float dx=p->query(x-.6f,z)-p->query(x+.6f,z);
        float dz=p->query(x,z-.6f)-p->query(x,z+.6f);
        if(isfinite(dx)&&isfinite(dz))*normal=simd_normalize(simd_make_float3(dx,1.2f,dz));
    }
}
SkyAero *sky_create(const SkyLaunch *s, SkyHeight query) {
    SkyAero *p=calloc(1,sizeof(*p));
    if(!p) return NULL;
    p->query=query;
    p->ground_y=s->ground_y;
    float mach=s->speed/aero_atmosphere_isa_with_offset(s->y,s->temperature_k_delta,simd_make_float3(0,0,0)).speedOfSoundMps;
    AeroAircraftModel *m=&p->model;
    aero_aircraft_init_f22(m,s->y,mach);
    m->isaTempOffsetK=s->temperature_k_delta;
    aero_aircraft_set_fuel_fraction(m,s->fuel_fraction);
    aero_aircraft_reset_flight(m,simd_make_float3(s->x,s->y,s->z),s->heading_deg,mach,s->grounded!=0);
    return p;
}
void sky_destroy(SkyAero *p){free(p);}
void sky_snapshot(const SkyAero *p, float state[SKY_CHANNELS]) {
    const AeroAircraftModel *m=&p->model;
    const AeroRigidBody *b=&m->body;
    for(int i=0;i<3;i++){
        state[i]=b->positionWorld[i];
        state[3+i]=b->velocityWorld[i];
        state[6+i]=b->angularVelocityBody[i];
        state[28+i]=m->gears[i].compressionM;
        state[31+i]=m->gears[i].onGround;
    }
    for(int i=0;i<4;i++)state[9+i]=b->orientation.vector[i];
    state[13]=m->gearDeployRatio;
    state[14]=m->thrusters[0].currentSpool;
    state[15]=m->telemetry.afterburnerRatio;
    state[16]=m->telemetry.machNumber;
    state[17]=m->telemetry.gLoadNormal;
    state[18]=m->telemetry.alphaRad;
    state[19]=m->telemetry.betaRad;
    state[20]=m->telemetry.totalDragN;
    state[21]=m->surfaces[0].lastTotalForceBody.y;
    state[22]=m->surfaces[1].lastTotalForceBody.y;
    state[23]=m->actuatedPitch;
    state[24]=m->actuatedRoll;
    state[25]=m->actuatedYaw;
    state[26]=m->actuatedAirbrake;
    state[27]=m->telemetry.weightOnWheels;
    state[34]=m->telemetry.trueAirspeedMps;
    state[35]=m->telemetry.totalThrustN;
    state[36]=m->telemetry.totalLiftN;
    for(int i=0;i<6;i++)state[37+i]=m->surfaces[i].currentDeflectionRad;
    const AeroFlightTelemetry *t=&m->telemetry;
    const AeroMassAndFuelSystem *fuel=&m->massFuel;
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
    state[63]=m->sas.autoThrottleEnabled;
    state[64]=m->sas.targetIASDesignKnots;
    state[65]=m->sas.targetMachNumber;
    for (int i=0;i<4;i++)state[66+i]=fuel->tanks[i].currentFuelKg;
    for (int i=0;i<3;i++){
        state[70+i]=b->centerOfMassBody[i];
        state[73+i]=b->inertiaBody[i];
    }
}
void sky_profile(SkyAero *p,uint32_t profile) {
    if(profile>2 || profile==p->model.skyProfile)return;
    p->model.skyProfile=profile;
    for(unsigned i=0;i<3;++i)p->model.gears[i].progressiveContact=profile!=0;
    p->model.gears[0].localMountPos.y=profile ? -.47f : -.65f;
}
void sky_step(SkyAero *p,const SkyControls *in) {
    const AeroControlInputs controls={in->pitch,in->roll,in->yaw,in->throttle,in->air_brake,in->wheel_brake,in->gear!=0};
    p->model.sas.enabled=in->sas!=0;
    const float h=AERO_DEFAULT_DT;
    // SkyArc-only: the original neutral-stick loop can oscillate at high
    // dynamic pressure. Filter its previous sample only during neutral trim.
    // A step replaces the sample with the actual force result for the HUD.
    AeroFlightTelemetry *t=&p->model.telemetry;
    if(in->smooth_trim && in->sas && fabsf(in->pitch)<=.02f && !t->weightOnWheels){
        if(!p->tracking)p->trim_load=t->gLoadNormal;
        p->tracking=1;
        p->trim_load+=(t->gLoadNormal-p->trim_load)*(h/(.085f+h));
        float u=fmaxf(0.f,fminf(1.f,(t->dynamicPressurePa-43500.f)/11500.f));
        t->gLoadNormal+=(p->trim_load-t->gLoadNormal)*u*u*(3.f-2.f*u);
    }else p->tracking=0;
    aero_aircraft_step(&p->model,&controls,h,contact,p);
}
void sky_motion(SkyAero *p,const float state[SKY_CHANNELS]) {
    AeroRigidBody *b=&p->model.body;
    for(int i=0;i<3;i++){
        b->positionWorld[i]=state[i];
        b->velocityWorld[i]=state[3+i];
        b->angularVelocityBody[i]=state[6+i];
    }
    b->orientation=simd_quaternion(state[9],state[10],state[11],state[12]);
}
void sky_body(SkyAero *p, const float state[SKY_CHANNELS]){
    sky_motion(p,state);
    p->tracking=0;
    p->model.gearDeployRatio=state[13];
    for(int i=0;i<2;i++)p->model.thrusters[i].currentSpool=state[14];
}
float sky_density(const SkyAero *p,float y){
    return sky_local_air(&p->model, y).densityKgM3;
}
void sky_environment(SkyAero *p, float east, float up, float south, float humidity) {
    p->model.ambientWindWorld = simd_make_float3(east, up, south);
    p->model.skyHumidity = humidity;
}
void sky_cold_start(SkyAero *p) {
    p->model.skyStarterTick = 1;
}
void sky_airdata(const SkyAero *p, float altitude, float mach, float out[5]) {
    AeroAtmosphereState a = sky_local_air(&p->model, altitude);
    out[0] = a.temperatureK;
    out[1] = a.pressurePa;
    out[2] = a.densityKgM3;
    out[3] = a.speedOfSoundMps;
    out[4] = a.skySectionFlow ? sky_calibrated_speed(mach, a.pressurePa)
                              : aero_airdata_calibrated_airspeed_mps(mach, a.pressurePa);
}
void sky_fuel(SkyAero *p,float fraction){aero_aircraft_set_fuel_fraction(&p->model,fraction);}
void sky_temperature(SkyAero *p,float delta){p->model.isaTempOffsetK=delta;p->tracking=0;}
void sky_hold(SkyAero *p, uint32_t enabled) {
    AeroAircraftModel *m=&p->model;
    m->sas.autoThrottleEnabled=enabled!=0;
    if(enabled){
        m->sas.targetIASDesignKnots=fmaxf(145.f,m->telemetry.calibratedAirspeedKnots);
        m->sas.targetMachNumber=fmaxf(.35f,m->telemetry.machNumber);
    }
    m->autoThrottleIntegrator=0.f;
}
