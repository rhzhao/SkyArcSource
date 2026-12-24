#include "Flight.h"
#include <algorithm>
#include <cmath>

namespace {
constexpr double dt = 1.0 / 120;
constexpr Gate route[RouteLength] = {
    {0, 310, 740, 89}, {107, 340, 1440, 93}, {200, 290, 2140, 90},
    {10, 240, 2840, 94}, {-175, 290, 3540, 90}, {-208, 385, 4240, 96},
    {-48, 350, 4940, 88}, {0, 310, 5640, 85}
};
constexpr Pose start{0,310,0,0,0,0,150};
float axis(float v) { return std::isfinite(v) ? std::clamp(v,-1.f,1.f) : 0; }
float mix(float a, float b, float t) { return a + (b-a)*t; }
}

struct Flight {
    Pose prev = start, pose = start;
    double debt = 0;
    int passed = 0, retries = 0;
    uint64_t ticks = 0;

    int mode = ModeRace, stage = Airborne, fault = NoFault;
    float gear = 0, offset = 0;
    bool reverse = false;

    void spawn() {
        if (mode == ModeRunway) {
            stage = Rolling;
            pose = {0,7,-2030,0,0,0,0};
        } else if (mode == ModeLanding) {
            stage = Approach;
            pose = {18,162,-3870,0,-0.076f,0,100};
        } else if (mode == ModeExplore) {
            stage = Airborne;
            pose = {203,395,-3270,0,0,-0.085f,143};
        } else {
            stage = Airborne;
            pose = start;
        }
        gear = stage == Airborne ? 0 : 1;
        prev = pose;
    }

    bool finished() const { return passed == RouteLength || stage == Parked; }

    void recover(int cause) {
        fault = cause;
        ++retries;
        spawn();
        if (passed) {
            auto a = route[passed-1], b = route[passed];
            pose.x = a.x;
            pose.y = a.y;
            pose.z = a.z;
            pose.heading = std::atan2(b.x-a.x, b.z-a.z);
        }
        prev = pose;
    }

    // Assisted launch and approach are game states, independent of rendering.
    void runway(Stick input) {
        auto &p = pose;
        if (stage == Braking) {
            p.pitch = mix(p.pitch,0,0.08f);
            p.bank = mix(p.bank,0,0.08f);
            p.heading = mix(p.heading,reverse ? std::copysign(3.14159265f,p.heading) : 0,0.08f);
            p.speed = std::max(0.f,p.speed-17.f*float(dt));
            p.z += (reverse ? -1 : 1)*p.speed*dt;
            if (p.speed == 0) stage = Parked;
            return;
        }
        p.speed = std::max(0.f,p.speed + (16.f+12.f*axis(input.throttle))*float(dt));
        p.z += p.speed*dt;
        if (p.speed > 74) {
            p.pitch = mix(p.pitch,0.14f,0.027f);
            if (p.pitch > .103f) stage = Climbing;
        }
    }

    void step(Stick input) {
        if (finished()) return;
        ++ticks;
        prev = pose;
        auto &p = pose;
        if (stage == Rolling || stage == Braking) { runway(input); return; }
        float roll = axis(input.roll), pitch = axis(input.pitch), power = axis(input.throttle);
        if (stage == Approach) {
            // The invisible guide aims for the middle of the touchdown zone.
            // Player input can leave the guide. Releasing the stick eases back.
            float remaining = std::max(120.f,-1840.f-p.z);
            float guide = std::clamp((4-p.y)/remaining,-.19f,.04f);
            p.pitch = mix(p.pitch,guide+.126f*pitch,.034f);
            p.bank = mix(p.bank,roll*.48f,.035f);
            p.heading = mix(p.heading,std::clamp((9-p.x)/remaining,-.3f,.3f)+roll*.27f,.019f);
            p.speed = mix(p.speed,98+power*29,.012f);
        } else {
            bool lifting = stage == Climbing;
            if (lifting && (p.y>125 || p.z > -600)) stage = Airborne;
            float authority = lifting ? std::clamp((p.y-8)/90,0.f,1.f) : 1;
            p.bank = mix(p.bank,roll*1.08f*authority,.037f);
            p.pitch = mix(p.pitch,lifting ? .17f+pitch*.10f : pitch*.58f,.03f);
            p.heading += .53f*std::sin(p.bank)*dt;
            p.speed = mix(p.speed,150+power*84,.008f);
        }
        float d = p.speed*dt;
        p.x += d*std::cos(p.pitch)*std::sin(p.heading);
        p.z += d*std::cos(p.pitch)*std::cos(p.heading);
        p.y += d*std::sin(p.pitch);
        if (mode != ModeRace) {
            if (stage != Approach) gear = std::clamp((78-p.y)*.025f,0.f,1.f);
            const bool onStrip = std::abs(p.x) <= 36 && p.z >= -2200 && p.z <= -200;
            const bool island = std::abs(p.x)<292 && p.z>=-2320 && p.z<=-85;
            if (p.y <= 7 && onStrip && p.pitch <= 0) {
                int direction = std::cos(p.heading) >= 0 ? 1 : -1;
                float available = direction > 0 ? -200-p.z : p.z+2200;
                if (std::abs(std::sin(p.heading))>.36f || p.pitch < -.32f ||
                    p.speed*p.speed/34.f+10 > available) {
                    recover(MissedRunway); return;
                }
                stage = Braking;
                p.y = 7;
                offset = std::abs(p.x);
                reverse = direction < 0;
                p.heading = std::remainder(p.heading,6.283185307f);
                prev.heading = p.heading;
                return;
            }
            if (stage == Approach && (p.y<=7 || p.z > -825)) { recover(MissedRunway); return; }
            if (p.y < (island ? 7.f : groundHeight(p.x,p.z)+2.f)) {
                recover(TerrainContact); return;
            }
            if (p.y>3000 || std::abs(p.x)>5400 || p.z< -5500 || p.z>9700) {
                recover(MapLimit); return;
            }
            return;
        }
        const Gate &g = route[passed];
        if (p.y < groundHeight(p.x,p.z)+5 || p.y > 1700 ||
            std::abs(p.x)>1800 || p.z < g.z-1800) { recover(TerrainContact); return; }
        if (prev.z < g.z && p.z >= g.z) {
            float t = (g.z-prev.z)/(p.z-prev.z);
            float x = mix(prev.x,p.x,t)-g.x, y = mix(prev.y,p.y,t)-g.y;
            if (x*x + y*y <= g.radius*g.radius) ++passed;
            else recover(MissedRing);
        }
    }
};

Flight *flightCreate() { return new Flight; }
void flightDestroy(Flight *s) { delete s; }
void flightReset(Flight *s) { *s = Flight{}; }
void flightBegin(Flight *s,int32_t mode) {
    flightReset(s);
    s->mode = std::clamp(int(mode),int(ModeRace),int(ModeExplore));
    s->spawn();
}
Gate routeGate(int32_t i) { return route[std::clamp(int(i),0,RouteLength-1)]; }
Snapshot flightUpdate(Flight *s, Stick input, double elapsed) {
    // Cap catch-up to eight ticks. Background time never becomes flight time.
    if (std::isfinite(elapsed)) s->debt += std::clamp(elapsed,0.0,8*dt);
    while (s->debt+1e-12 >= dt) {
        s->step(input);
        s->debt -= dt;
    }
    Pose a = s->prev, b = s->pose;
    float t = s->finished() ? 1 : std::max(0.f,float(s->debt/dt));
    Pose p{mix(a.x,b.x,t), mix(a.y,b.y,t), mix(a.z,b.z,t),
           mix(a.bank,b.bank,t),mix(a.pitch,b.pitch,t),mix(a.heading,b.heading,t),
           mix(a.speed,b.speed,t)};
    return {p,routeGate(s->passed),s->passed,s->finished(),s->retries,float(s->ticks*dt),
            s->stage,s->fault,s->gear,s->offset};
}

float groundHeight(float x, float z) {
    // The central channel is clear for the entire course.
    float k = std::abs(x - 130*std::sin(z*.002f)) - 380;
    if (z > -2510 && z < 100) k = std::min(k,std::abs(x)-415);
    if (k <= 0) return 0;
    float hills = 0.55f + 0.22f*std::sin(z*.0031f+x*.0013f)
                 + 0.14f*std::cos(x*.005f-z*.0041f)
                 + 0.06f*std::sin(x*.015f+z*.011f)
                 + 0.03f*std::cos(x*.039f-z*.028f);
    return std::max(0.f, std::min(1.f,std::max(0.f,k/2100))*hills*1620
                    + std::min(0.f,k+160));
}
