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

    void recover() {
        ++retries;
        pose = start;
        if (passed) {
            auto a = route[passed-1], b = route[passed];
            pose.x = a.x;
            pose.y = a.y;
            pose.z = a.z;
            pose.heading = std::atan2(b.x-a.x, b.z-a.z);
        }
        prev = pose;
    }

    void step(Stick input) {
        if (passed == RouteLength) return;
        ++ticks;
        prev = pose;
        auto &p = pose;
        // Arcade response curves. Angles are in radians, positive bank turns right.
        p.bank = mix(p.bank, axis(input.roll)*1.08f, 0.037f);
        p.pitch = mix(p.pitch, axis(input.pitch)*0.58f, 0.03f);
        p.heading += 0.53f*std::sin(p.bank)*dt;
        p.speed = mix(p.speed, 150 + axis(input.throttle)*84, 0.008f);
        float d = p.speed*dt;
        p.x += d*std::cos(p.pitch)*std::sin(p.heading);
        p.z += d*std::cos(p.pitch)*std::cos(p.heading);
        p.y += d*std::sin(p.pitch);

        const Gate &g = route[passed];
        if (p.y < groundHeight(p.x,p.z)+5 || p.y > 1700 ||
            std::abs(p.x)>1800 || p.z < g.z-1800) { recover(); return; }
        if (prev.z < g.z && p.z >= g.z) {
            float t = (g.z-prev.z)/(p.z-prev.z);
            float x = mix(prev.x,p.x,t)-g.x, y = mix(prev.y,p.y,t)-g.y;
            if (x*x + y*y <= g.radius*g.radius) ++passed;
            else recover();
        }
    }
};

Flight *flightCreate() { return new Flight; }
void flightDestroy(Flight *s) { delete s; }
void flightReset(Flight *s) { *s = Flight{}; }
Gate routeGate(int32_t i) { return route[std::clamp(int(i),0,RouteLength-1)]; }
Snapshot flightUpdate(Flight *s, Stick input, double elapsed) {
    // Cap catch-up to eight ticks. Background time never becomes flight time.
    if (std::isfinite(elapsed)) s->debt += std::clamp(elapsed,0.0,8*dt);
    while (s->debt+1e-12 >= dt) {
        s->step(input);
        s->debt -= dt;
    }
    Pose a = s->prev, b = s->pose;
    float t = s->passed == RouteLength ? 1 : std::max(0.f,float(s->debt/dt));
    Pose p{mix(a.x,b.x,t), mix(a.y,b.y,t), mix(a.z,b.z,t),
           mix(a.bank,b.bank,t),mix(a.pitch,b.pitch,t),mix(a.heading,b.heading,t),
           mix(a.speed,b.speed,t)};
    return {p,routeGate(s->passed),s->passed,s->passed==RouteLength,s->retries,float(s->ticks*dt)};
}

float groundHeight(float x, float z) {
    // The central channel is clear for the entire course.
    float k = std::abs(x - 130*std::sin(z*.002f)) - 380;
    float hills = 0.55f + 0.22f*std::sin(z*.0031f+x*.0013f)
                 + 0.14f*std::cos(x*.005f-z*.0041f)
                 + 0.06f*std::sin(x*.015f+z*.011f)
                 + 0.03f*std::cos(x*.039f-z*.028f);
    return std::max(0.f, std::min(1.f,std::max(0.f,k/2100))*hills*1620
                    + std::min(0.f,k+160));
}
