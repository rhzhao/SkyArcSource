#include "Flight.h"
#include <algorithm>
#include <array>
#include <cmath>

namespace {
constexpr double dt = 1.0 / 120;
constexpr Gate route[RouteLength] = {
    {0, 310, 740, 89}, {107, 340, 1440, 93}, {200, 290, 2140, 90},
    {10, 240, 2840, 94}, {-175, 290, 3540, 90}, {-208, 385, 4240, 96},
    {-48, 350, 4940, 88}, {0, 310, 5640, 85}
};
constexpr Pose start{0,310,0,0,0,0,150};
constexpr Pose regions[RegionCount] = {
    {203,395,-3270,0,0,-0.085f,143},     // Bay Field
    {-6500,1270,10000,0,0,0.12f,150},   // Snow Ridge
    {6400,630,-8400,0,0,0.09f,150},    // Emerald Isles
    {6600,700,10000,0,0,0.07f,150},      // Red Canyon
    {820,298,-2310,0,0,.14f,144},        // Harbor
    {-3400,288,2500,0,0,2.70f,137}       // Forest
};
int validRegion(int32_t region) { return region >= 0 && region < RegionCount ? region : 0; }
float axis(float v) { return std::isfinite(v) ? std::clamp(v,-1.f,1.f) : 0; }
float mix(float a, float b, float t) { return a + (b-a)*t; }
}

struct Flight {
    Pose prev = start, pose = start;
    double debt = 0;
    int passed = 0, retries = 0;
    uint64_t ticks = 0;

    int mode = ModeRace, region = 0, stage = Airborne, fault = NoFault;
    int gearMode = GearAuto;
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
            pose = regions[region];
        } else {
            stage = Airborne;
            pose = start;
        }
        gearMode = GearAuto;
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
        float thrust = axis(input.throttle);
        float acceleration = 16 + 16*thrust;
        if (thrust <= -1.f) acceleration -= 6;
        p.speed = std::max(0.f,p.speed + acceleration*float(dt));
        p.z += p.speed*dt;
        if (p.z > -200) { recover(MissedRunway); return; }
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
        // Gear travel is continuous even when the command reverses in flight.
        const bool automatic = stage == Approach || p.y < 78 + std::max(0.f,-p.speed*std::sin(p.pitch));
        float target = gearMode == GearDown || (gearMode == GearAuto && automatic) ? 1.f : 0.f;
        const float travel = float(dt)/1.2f;
        gear += std::clamp(target-gear,-travel,travel);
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
            const bool onStrip = std::abs(p.x) <= 36 && p.z >= -2200 && p.z <= -200;
            const bool island = std::abs(p.x)<292 && p.z>=-2320 && p.z<=-85;
            if (p.y <= 7 && onStrip && p.pitch <= 0) {
                if (gear < .999f) { recover(GearNotDown); return; }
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
            const bool city = p.x>=630 && p.x<=1610 && p.z>=-1760 && p.z<=320;
            if (p.y < (city ? 8.f : island ? 7.f : groundHeight(p.x,p.z)+2.f)) {
                recover(TerrainContact); return;
            }
            if (p.y>3000 || std::abs(p.x)>WorldHalfX || p.z<WorldMinZ || p.z>WorldMaxZ) {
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
void flightSetGear(Flight *s,int32_t mode) {
    if (mode < GearAuto || mode > GearDown || s->finished()) return;
    if (mode == GearUp && (s->stage == Rolling || s->stage == Braking)) return;
    s->gearMode = mode;
}
Pose regionPose(int32_t region) { return regions[validRegion(region)]; }
void flightSetRegion(Flight *s,int32_t region) {
    if (s->mode != ModeExplore) return;
    *s = Flight{};
    s->mode = ModeExplore;
    s->region = validRegion(region);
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
            s->stage,s->fault,s->gear,s->offset,s->gearMode};
}

Snapshot flightCityContact(Flight *s) {
    if (s->stage == Airborne && !s->finished()) s->recover(CityContact);
    return flightUpdate(s,{},0);
}

namespace {
// Coordinate-based, read-only noise. Mesh tiles can sample in any order and
// share exactly the same world-space heights as collision and the map.
constexpr auto makeLattice() {
    std::array<float,128*128> values{};
    uint32_t bits = 0x6d52fea1u;
    for (auto &value : values) {
        bits ^= bits << 13; bits ^= bits >> 17; bits ^= bits << 5;
        value = float(bits >> 8) * (1.f/8388608.f) - 1.f;
    }
    return values;
}
constexpr auto lattice = makeLattice();
float ease(float t) { return t*t*(3-2*t); }
float ramp(float a, float b, float t) { return ease(std::clamp((t-a)/(b-a),0.f,1.f)); }
float noise(float x, float z) {
    float u = std::floor(x), v = std::floor(z);
    int a = int(u)&127, b = (a+1)&127, c = (int(v)&127)*128, d = (c+128)&16383;
    float t = ease(x-u);
    return mix(mix(lattice[c+a],lattice[c+b],t),
               mix(lattice[d+a],lattice[d+b],t),ease(z-v));
}
}

float groundHeight(float x, float z) {
    // Distances in kilometres for terrain synthesis. The flight boundary
    // limits the player only, leaving the horizon continuous outside it.
    x *= .001f; z *= .001f;
    float ax = std::abs(x);
    if (ax <= .50f && z >= -4.3f && z <= 6.f) return 0;
    // Different rotations on each octave keep slopes off the grid axes.
    float broad = noise(.26f*x+.18f*z, .26f*z-.18f*x);
    float folds = noise(.77f*x-.33f*z+19, .77f*z+.33f*x-43);
    float mid = noise(1.26f*x+1.34f*z+21, 1.26f*z-1.34f*x);
    float fine = noise(4.45f*x-.89f*z, 4.45f*z+.89f*x);
    float rough = .23f*mid+.09f*fine;
    float mass = broad + .45f*folds + rough;

    // A long, asymmetric inlet. The airport and every gate sit inside its
    // flat central channel. Beyond the two headlands it opens into the sea.
    float width = .97f + .26f*broad + .10f*folds + .10f*mid;
    float coast = ramp(width,width+1.9f+.76f*broad,ax);
    float coastal = (415.f+680.f*mass) * coast;
    float offshore = 730.f*mass-220.f;
    float basin = ramp(-8.4f,-4.4f,z)*(1-ramp(6.2f,9.f,z));
    float height = mix(offshore,coastal,basin);
    float side = ramp(2,4.8f,ax+.63f*mass);

    if (x > 0 && z < -3 && side > 0) {
        // A broken chain of small volcanic islands with a low central pass.
        float swell = noise(.56f*x+.20f*z, .56f*z-.20f*x);
        float peaks = .54f*folds + .46f*mid + .12f*fine + .35f*swell;
        float isle = 710.f*peaks-87.f;
        // Distinct volcanic cones around the strait by the island departure.
        auto cone = [&](float cx,float cz,float sx,float sz,float high) {
            float a=(x-cx)*sx, b=(z-cz)*sz;
            float radius=a*a+b*b + .32f*folds + .37f*mid + .13f*fine;
            return high*(1-ramp(-.22f,1.55f,radius))-53;
        };
        isle = std::max({isle,cone(5.37f,-7.43f,1.58f,1.12f,435),
                        cone(7.65f,-6.76f,1.30f,1.59f,352),
                        cone(6.23f,-5.46f,2.01f,1.47f,270)});
        float channel = std::abs(x-6.4f-.09f*(z+8.4f)+.2f*swell);
        isle *= .45f+.55f*ramp(.18f,.83f,channel);
        height = mix(height,isle,side*ramp(3,5.3f,-z));
    } else if (z > 3 && side > 0) {
        float blend = side*ramp(3,7.5f,z);
        if (x < 0) {
            // Glacial trough between two serrated ridges, rising to a saddle.
            float river = std::abs(x+6.5f-.12f*(z-10)+.33f*broad+.13f*folds);
            float exposed = ramp(.19f,2.18f,river+.37f*rough);
            float ridge = 1550.f+666.f*broad+230.f*mid+122.f*fine-540.f*std::abs(folds);
            float saddle = 690.f*ramp(12.8f,15.f,z);
            float snow = 285.f+125.f*mass+saddle+exposed*ridge;
            height = mix(height,snow,blend);
        } else {
            // Stepped sandstone benches above a winding ribbon of water.
            float river = std::abs(x-6.6f-.07f*(z-10)+.42f*broad+.12f*folds);
            float rim = river+.22f*mid+.07f*fine;
            float cap = 210.f*ramp(.13f,.49f,rim)+375.f*ramp(.54f,.8f,rim)
                      + 305.f*ramp(1.02f,1.47f,rim);
            float mesa = cap*(.92f+.22f*mass)+380.f*ramp(.18f,.84f,mass)-42;
            height = mix(height,mesa,blend);
        }
    }
    // A protected inlet under the waterfront and piers. Keep the port clear
    // of the 32 m shore samples, then ease back into the hills to the east.
    if (x > 0 && x < 2.65f && z > -2.8f && z < 1.35f) {
        float shore = std::max(x-1.72f,std::abs(z+.72f)-1.22f);
        height *= ramp(0,.86f,shore);
    }
    // Folded rock faces share a continuous function with flight and the
    // chart. Only the close mountain mesh resolves the shortest wavelengths.
    if (height > 760.f) {
        float u = 10.4f*x+5.7f*z, v = 5.7f*x-10.4f*z;
        float spine = .36f-std::abs(noise(u+mid,v+folds));
        float scree = noise(1.72f*v+.58f*u,1.63f*u-.51f*v);
        height += ramp(760,1320,height)*(42*spine+9*scree);
    }
    // A soft ceiling avoids planar cuts across the highest peaks.
    if (height > 1900) return 1900 + 300*(height-1900)/(height-1600);
    return std::max(height,0.f);
}
