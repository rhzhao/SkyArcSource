#include "Flight.h"
#include <cstdio>
#include <cmath>
#include <algorithm>
int main(){
for(float yaw: {-.70f,-.36f,-.2f, .04f,.18f,.35f,.70f,1.f,2.7f,3.14f}) for(int x=-9200;x<=-2400;x+=200)for(int z=-2500;z<=4000;z+=500){
float lo=2200,hi=0,avg=0,score=0;
for(int i=0;i<=3000;i+=50){
float h=groundHeight(x+i*sin(yaw),z+i*cos(yaw));lo=std::min(h,lo); hi=std::max(h,hi); avg+=h/61;
if(i<=1600) for(int b=-360;b<=360;b+=40) {
auto a=x+i*sin(yaw)+b;
auto l=groundHeight(a,z+i*cos(yaw));if(l>=40&&l<=680){
float k=hypotf(l-groundHeight(a-32,z+i*cos(yaw)),l-groundHeight(a,z+i*cos(yaw)-32));
score+=std::max(0.f,1-k/18);
}}}
if(hi<600&&lo>25&&score>190)printf("%03.0f x%d z%d %.0f %.0f %.0f start %.0f yaw %.2f\n",score-(hi-avg)*.42f,x,z,lo,hi,avg,groundHeight(x,z),yaw);
}}
