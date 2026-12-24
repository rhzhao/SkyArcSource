#include "../Core/Flight.h"
#include <cassert>
#include <cmath>
#include <cstdio>
#include <chrono>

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
    auto begin=std::chrono::steady_clock::now();
    for(int i=0;i<1000000;i++) flightUpdate(f,{.13f,.02f,.1f},1./120);
    auto ns=std::chrono::duration<double,std::nano>(std::chrono::steady_clock::now()-begin).count();
    printf("Core only: %.1f ns/update, 1M updates, retries=%d\n",ns/1e6,flightUpdate(f,{},0).retries);
    flightDestroy(f);
}
