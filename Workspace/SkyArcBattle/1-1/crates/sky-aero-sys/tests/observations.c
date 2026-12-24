// Only linked by the standalone differential oracle. The pinned sky_bridge.c
// places AeroAircraftModel first in SkyAero. C permits a pointer to the struct
// to be converted to a pointer to its initial member (C17 6.7.2.1 para 15).
#include "AeroPhysicsCore.h"
#include "sky_bridge.h"

uint32_t oracle_extra(const SkyAero *p, float rig[10], float panels[8][4]) {
    const AeroAircraftModel *m = (const AeroAircraftModel *)p;
    const AeroVisualRigState *r = &m->visualRig;
    rig[0] = r->leftFlaperonRad;
    rig[1] = r->rightFlaperonRad;
    rig[2] = r->leftStabilatorRad;
    rig[3] = r->rightStabilatorRad;
    rig[4] = r->leftRudderRad;
    rig[5] = r->rightRudderRad;
    rig[6] = r->leftNozzlePitchRad;
    rig[7] = r->rightNozzlePitchRad;
    rig[8] = r->gearDeployRatio;
    rig[9] = r->canopyOpenRatio;
    for (uint32_t i = 0; i < m->surfaceCount && i < 8; i++) {
        const AeroSurfaceElement *s = &m->surfaces[i];
        panels[i][0] = (float)s->role;
        panels[i][1] = s->lastLocalAlphaRad;
        panels[i][2] = s->lastDynamicPressurePa;
        panels[i][3] = s->lastStallFraction;
    }
    return m->surfaceCount;
}

void oracle_benches(SkyAero *p, float kg, float h, float mach, float alpha,
                    float pitch, float throttle, float out[7]) {
    AeroAircraftModel *m = (AeroAircraftModel *)p;
    aero_aircraft_set_payload_mass(m, kg);
    aero_aircraft_wind_tunnel_eval(m, h, mach, alpha, pitch, out, out + 1, out + 2);
    aero_aircraft_engine_test_stand_eval(m, h, mach, throttle, out + 3, out + 4, out + 5, out + 6);
}
