#include "../Core/Flight.h"
#include <cassert>
#include <cmath>
#include <cstdio>
#include <chrono>
#include <initializer_list>

int main() {
    auto f = flightCreate();
    auto run = [&](int fps) {
        flightReset(f);
        for (int i=0;i<fps*3;i++) flightUpdate(f,{0.19f,0.1f,0.4f},1./fps);
        return flightUpdate(f,{},0);
    };
    auto a = run(30), b = run(60), c = run(120);
    assert(a.pose.x == b.pose.x && a.pose.x == c.pose.x && a.pose.z == c.pose.z);
    assert(a.pose.x>0 && a.pose.y>310 && a.pose.speed>150);
    flightReset(f);
    assert(flightUpdate(f,{},10).seconds < .067);
    assert(flightUpdate(f,{},-1).seconds == flightUpdate(f,{},NAN).seconds);
    flightReset(f);
    for (int i=0;i<600;i++) flightUpdate(f,{},1./60);
    auto miss = flightUpdate(f,{},0);
    assert(miss.passed==1 && miss.retries==1);
    flightReset(f);
    for (int i=0;i<200;i++) flightUpdate(f,{0,-1,1},1./60);
    assert(flightUpdate(f,{},0).retries>0);
    flightReset(f);
    auto state = flightUpdate(f,{},0);
    for (int i=0;i<3600 && !state.finished;i++) {
        auto p=state.pose;
        auto g=state.target;
        float h=std::atan2(g.x-p.x,g.z-p.z);
        Stick stick{3*(h-p.heading),(g.y-p.y)*.008f,0};
        state=flightUpdate(f,stick,1./60);
    }
    assert(state.finished && state.passed==RouteLength && !state.retries);
    assert(flightUpdate(f,{},.05).seconds == state.seconds);
    printf("PASS: pacing, input, time cap, missed gate, terrain, all %d gates in %.2f s, finish freeze\n",state.passed,state.seconds);
    flightReset(f);
    for (int fps : {30,60,120}) {
        auto advance = [&](Stick stick,int frames) {
            for(int i=0;i<frames;i++) state = flightUpdate(f,stick,1./fps);
        };
        flightBegin(f, ModeRunway);
        advance({},fps*2);
        assert(state.stage==Rolling && state.gear==1 && state.pose.speed>0);
        advance({},fps*4);
        assert(state.stage==Climbing && state.pose.y>7);
        advance({},fps*9);
        assert(state.stage==Airborne && state.gear==0 && !state.retries && !state.passed);
        flightBegin(f, ModeLanding);
        advance({},fps*22);
        assert(state.stage==Braking && state.pose.y == 7);
        advance({},fps*10);
        assert(state.finished && state.stage==Parked && !state.retries);
        assert(state.pose.speed == 0 && state.pose.z < -200 && state.landingOffset < 36);
        printf("PASS: %d fps launch, climb, assisted landing and stop at z=%.1f; %.1fm offset\n",
               fps,state.pose.z,state.landingOffset);
        flightBegin(f,ModeLanding);
        advance({},fps*19);
        advance({-.68f,0,0},fps/2);
        advance({},fps*9);
        printf("Manual correction: %.2fm offset, retries %d\n",state.landingOffset,state.retries);
        assert(state.finished && state.landingOffset<=5 && state.retries==0);
        flightBegin(f, ModeLanding);
        advance({1,-1,0},fps*14);
        assert(state.retries && state.lastFault==MissedRunway);
        flightBegin(f,ModeExplore);
        advance({},fps*4);
        assert(!state.passed && !state.finished && state.stage==Airborne && state.pose.y==395);
        advance({0,1,0},fps*40);
        assert(state.retries && state.lastFault==MapLimit);
        flightBegin(f, ModeRunway);
        flightSetGear(f,GearUp);
        advance({0,0,-1},fps*10);
        assert(state.stage==Rolling && state.pose.speed==0 && state.gear==1 && state.gearMode==GearAuto);
        advance({0,0,1},fps*4);
        assert(state.stage==Climbing);
        flightSetGear(f,GearDown);
        advance({0,0,1},fps*10);
        assert(!state.retries && state.gear==1 && state.pose.speed>230);
        flightSetGear(f,GearUp);
        advance({},fps/2);
        float half = state.gear;
        assert(half>.49f && half<.69f);
        flightSetGear(f,GearDown);
        advance({},fps/4);
        assert(state.gear>half && state.gear<1);
        flightSetGear(f,GearAuto);
        advance({0,0,-1},fps*7);
        assert(state.gear==0 && state.pose.speed<67);
        flightBegin(f,ModeLanding);
        flightSetGear(f,GearUp);
        advance({},fps*22);
        assert(state.lastFault==GearNotDown && state.retries==1 && state.gearMode==GearAuto);
        flightBegin(f,ModeLanding);
        flightSetGear(f,GearUp);
        advance({},fps*9);
        flightSetGear(f,GearDown);
        advance({},fps*20);
        assert(state.finished && state.gear==1 && !state.retries);
        printf("PASS: %d fps throttle extremes, ground lock, reversible gear, missed and successful landing\n",fps);
    }
    // Navigation and terrain remain in the same coordinates at every scale.
    static_assert(2*WorldHalfX*(WorldMaxZ-WorldMinZ) == 4*10800*15200);
    for (int i=0;i<RegionCount;++i) {
        const Pose home = regionPose(i);
        flightBegin(f,ModeExplore);
        flightSetRegion(f,i);
        auto initial = flightUpdate(f,{},0);
        assert(initial.pose.x==home.x && initial.pose.z==home.z);
        for (int j=0;j<60*20;++j) state = flightUpdate(f,{},1./60);
        assert(!state.retries && std::hypot(state.pose.z-home.z,state.pose.x-home.x) > 2800);
        for (int j=0;j<60*30 && !state.retries;++j) state = flightUpdate(f,{0,-1,1},1./60);
        assert(state.retries==1 && state.lastFault==TerrainContact);
        assert(std::abs(state.pose.z-home.z)<5 && std::abs(state.pose.x-home.x)<5);
    }
    flightSetRegion(f,4);
    for (int i=0;i<60*10;++i) state = flightUpdate(f,{},1./60);
    assert(state.pose.z > -1000 && !state.retries);
    state = flightCityContact(f);
    assert(state.retries==1 && state.lastFault==CityContact && state.pose.z==regionPose(4).z);
    flightSetGear(f,73);
    assert(flightUpdate(f,{},0).gearMode==GearAuto);
    flightSetRegion(f,-1);
    assert(flightUpdate(f,{},0).pose.x==regionPose(0).x);
    flightBegin(f,ModeLanding);
    flightSetRegion(f,3);
    assert(flightUpdate(f,{},0).stage==Approach);
    flightBegin(f,ModeExplore);
    flightSetRegion(f,1);
    for (int j=0;j<60*60;++j) {
        state = flightUpdate(f,{0,j<60*14 ? 1.f : 0.f,0},1./60);
        if (state.retries) break;
    }
    assert(state.retries==1 && state.lastFault==MapLimit && state.seconds>49.f);
    for (int z=-4200;z<=6000;z+=60)
        for (int x=-480;x<=480;x+=60) assert(groundHeight(x,z)==0);
    for(int z=-1860;z<420;z+=32)
        for(int x=510;x<1650;x+=32) assert(groundHeight(x,z)==0);
    int sea=0;
    float summit=0;
    const auto t0=std::chrono::steady_clock::now();
    for (int j=0;j<1000;++j) {
        const float z=WorldMinZ + (WorldMaxZ-WorldMinZ)*j/999.f;
        for (int i=0;i<1000;++i) {
            const float x=-WorldHalfX + 2*WorldHalfX*i/999.f;
            const float h=groundHeight(x,z);
            assert(std::isfinite(h) && h>=0 && h<=2200);
            sea += h==0;
            summit = std::fmax(summit,h);
        }
    }
    assert(sea>100000 && sea<850000 && summit>1800);
    const auto ms=std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-t0).count();
    printf("PASS: six regions, recovery, bounds, %.1f%% sea, peak %.1f m, 1M samples %.1f ms\n",sea*.0001,summit,ms);
    flightReset(f);
    auto begin=std::chrono::steady_clock::now();
    for(int i=0;i<1000000;i++) flightUpdate(f,{.13f,.02f,.1f},1./120);
    auto ns=std::chrono::duration<double,std::nano>(std::chrono::steady_clock::now()-begin).count();
    printf("Core only: %.1f ns/update, 1M updates, retries=%d\n",ns/1e6,flightUpdate(f,{},0).retries);
    flightDestroy(f);
}
