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
        advance({0,0,-1},fps*25);
        assert(!state.retries && state.pose.y>7);
    }
    flightReset(f);
    auto begin=std::chrono::steady_clock::now();
    for(int i=0;i<1000000;i++) flightUpdate(f,{.13f,.02f,.1f},1./120);
    auto ns=std::chrono::duration<double,std::nano>(std::chrono::steady_clock::now()-begin).count();
    printf("Core only: %.1f ns/update, 1M updates, retries=%d\n",ns/1e6,flightUpdate(f,{},0).retries);
    flightDestroy(f);
}
