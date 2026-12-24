// macOS ground truth. Compile this harness with the original platform SIMD
// headers and game solver. No WebAssembly bridge or SIMD adapter is involved.
#include "AeroPhysicsCore.h"
#include <stdio.h>
#include <math.h>

static void floor24(float x,float z,void *ctx,float *height,simd_float3 *normal) {
    *height=24.f;*normal=simd_make_float3(0,1,0);
}
int main(void){
    AeroAircraftModel m;
    float x,y,z,heading,speed,p,r,u,gas,air,brake,fraction,temp;
    int ground,gear,sas,n,hold;
    while(scanf("%f%f%f%f%f%d%d%f%f",&x,&y,&z,&heading,&speed,&ground,&n,&fraction,&temp)==9){
        float mach=speed/aero_atmosphere_isa_with_offset(y,temp,simd_make_float3(0,0,0)).speedOfSoundMps;
        aero_aircraft_init_f22(&m,y,mach);
        m.isaTempOffsetK=temp;
        aero_aircraft_set_fuel_fraction(&m,fraction);
        aero_aircraft_reset_flight(&m,simd_make_float3(x,y,z),heading,mach,ground);
        // Same explicit saved approach used by route 08.
        if(ground==0&&speed==104){
            m.body.velocityWorld.y=-2.6f;
            m.body.orientation=simd_quaternion(.038f,simd_make_float3(1,0,0));
            m.gearDeployRatio=1;
            m.thrusters[0].currentSpool=m.thrusters[1].currentSpool=.155f;
        }
        for(int i=0;i<n;i++){
            if(scanf("%f%f%f%f%f%f%d%d%d",&p,&r,&u,&gas,&air,&brake,&gear,&sas,&hold)!=9)return 1;
            AeroControlInputs cmd={p,r,u,gas,air,brake,gear};
            m.sas.enabled=sas;
            if(hold){
                m.sas.autoThrottleEnabled=true;
                m.sas.targetIASDesignKnots=fmaxf(145.f,m.telemetry.calibratedAirspeedKnots);
                m.sas.targetMachNumber=fmaxf(.35f,m.telemetry.machNumber);
                m.autoThrottleIntegrator=0;
            }
            aero_aircraft_step(&m,&cmd,AERO_DEFAULT_DT,floor24,NULL);
            const AeroRigidBody *b=&m.body;
            for(int k=0;k<3;k++)printf("%.9g ",b->positionWorld[k]);
            for(int k=0;k<3;k++)printf("%.9g ",b->velocityWorld[k]);
            for(int k=0;k<3;k++)printf("%.9g ",b->angularVelocityBody[k]);
            for(int k=0;k<4;k++)printf("%.9g ",b->orientation.vector[k]);
            printf("%.9g %.9g %.9g %.9g %.9g %d ",m.gearDeployRatio,m.actuatedPitch,m.actuatedRoll,m.telemetry.machNumber,m.telemetry.gLoadNormal,m.telemetry.weightOnWheels);
            const AeroFlightTelemetry *t=&m.telemetry;
            const float extra[]={
                t->calibratedAirspeedKnots,t->avgN1FanPct,t->avgN2CorePct,t->avgEGTCelsius,
                b->massKg,m.massFuel.totalFuelKg,t->totalFuelFlowKgS,t->structuralGLimitPos,
                t->totalThrustN,t->grossThrustN,t->ramDragN,t->specificExcessPowerMps,
                t->groundEffectFactor,t->effectiveThrottle,b->centerOfMassBody.z,b->inertiaBody.z
            };
            const int size=sizeof(extra)/sizeof(float);
            for(int j=0;j<size;j++)printf("%.9g%c",extra[j],j+1<size?' ':'\n');
        }
    }
    return 0;
}
