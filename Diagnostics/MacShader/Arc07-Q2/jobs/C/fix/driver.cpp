// Feeds the same inputs to F (ref) and a candidate (alt), and compares colour bits, ray order and work.
// usage: run dusk cases set helper tag...     helper: 0 live pixel, 1 alt is a helper thread
#include "host.h"
#include <cstdlib>
#include <random>
#include <string>
#include <vector>
Tally tally;float g_salt,g_fix;long leafc[6];bool g_miss,g_helper,g_nosun,g_night;unsigned g_bits;namespace metal{float3 ddx,ddy;}
Out ref(const In&);Out alt(const In&);
typedef metal::float3 V;
static std::mt19937 rng(228406);
static float U(float a,float b){return a+(b-a)*(float)(rng()>>8)/16777216.f;}
static float ulp(float x,int k){for(;k>0;k--)x=nextafterf(x,INFINITY);for(;k<0;k++)x=nextafterf(x,-INFINITY);return x;}
template<int N>static float pick(const float(&a)[N]){return ulp(a[rng()%N],(int)(rng()%9)-4);}
static V unit(){V v;do{v=V{U(-1,1),U(-1,1),U(-1,1)};}while(metal::dot(v,v)>1.f||metal::dot(v,v)<.01f);return metal::normalize(v);}
static V flat(){float a=U(0,6.2831853f);V v={cosf(a),0.f,sinf(a)};return v;}

static void base(In&q,int i,bool dusk,float tag){
 memset(&q,0,sizeof q);q.fix=1e9f;
 V sun=dusk?V{-.86f,.27f,.43f}:V{.45f,.72f,-.52f};sun=metal::normalize(sun);q.sun=metal::float4{sun.x,sun.y,sun.z,dusk?.24f:1.f};
 q.eye=metal::float4{U(-60,60),U(20,900),U(-60,60),U(0,500)};
 float d=U(0,1);d=20+4000*d*d;float th=U(0,6.2831853f);q.p=q.eye.xyz+V{cosf(th)*d,-U(-.25f,.6f)*fminf(d,900.f),sinf(th)*d};
 float a0=U(0,6.2831853f);V n={cosf(a0),i%4?0.f:U(-.9f,.9f),sinf(a0)};if(i%17==0)n=V{-sun.z,0,sun.x};q.n=metal::normalize(n);
 if(metal::dot(q.n,V(q.p-q.eye.xyz))>0)q.n=-q.n;
 q.p.x+=2000;q.p.z-=2500;q.eye.x+=2000;q.eye.z-=2500;q.seat=i%2?0.f:-6.f;
 q.paint=metal::float4{U(0,.6f),U(0,.6f),U(0,.6f),tag};q.part=3.5f;q.climate=dusk?0.f:(float)(i%3);q.fogr=dusk||i%5?0.f:U(1000,16000);q.salt=(float)(i%97);
 q.dx=V{U(0,.4f),U(-.2f,.2f),U(0,.4f)};q.dy=V{0,U(.01f,.5f),0};q.optics_x=1;q.flap=i%2?0.f:1.f;q.canopy=i%3?1.f:0.f;
}
static void near_aircraft(In&q){q.origin.xyz=q.p+q.n*U(3,9)+V{U(-3,3),U(-3,3),U(-3,3)};q.eye.xyz-=q.origin.xyz;q.canopy=0;}
static void glint(In&q){q.sun.y=U(-.09f,.09f);q.sun.xyz=metal::normalize(V(q.sun.xyz));V e=metal::normalize(V(q.p-q.eye.xyz-q.origin.xyz));q.n=metal::normalize(V(q.sun.xyz-e+V{U(-.01f,.01f),U(-.01f,.01f),U(-.01f,.01f)}));}
static void period(In&q,int i){q.bits=i%5?1u:31u;q.nosun=i%2;}

// Exact limits of each skipped term, a few ulp to both sides.
static void glass_y(In&q,int i){
 static const float y[]={-.04f,0.f,.025f,.06f,-.0400001f,-.0399999f};
 q.mode=3;float t=i%3?pick(y):U(-.2f,.2f);V a=flat();float c=sqrtf(1.f-t*t);V e={a.x*c,t,a.z*c};q.ho=q.eye.xyz+e*U(20,3400);
 V n=flat();if(metal::dot(n,e)>0)n=-n;if(i%4==0){q.sun.xyz=metal::normalize(V{U(-1,1),U(-.1f,.6f),U(-1,1)});V m=metal::normalize(V(q.sun.xyz-e));if(metal::dot(m,e)<0)n=m;}
 q.hf=n;q.hc=q.paint;q.hd=i%5?U(0,1):0.f;q.hfp=U(.01f,.9f);q.flag=i%2;
 if(i%8==0){q.optics_x=(float)(i/8%3-1);q.origin.w=(float)(i/24%2);}
}
// glass_y() behind a far eye rounds the direction by up to about 1e-6. With the eye at 0 it stays within a few ulp of -0.04: count below, at, above.
static void near_limit(const In&q,long*edge){
 V r=metal::reflect(metal::normalize(V(q.ho-q.origin.xyz-q.eye.xyz)),q.hf);float at=-.04f;
 if(r.y>=ulp(at,-4)&&r.y<=ulp(at,4))edge[r.y<at?0:r.y==at?1:2]++;
}
static void wall(In&q,int i){
 q.mode=1;q.ho=V{2000+U(-900,900),U(0,300),-2500+U(-900,900)};q.hr=unit();if(i%3)q.hr=metal::normalize(V{q.hr.x,-fabsf(q.hr.y)*.4f,q.hr.z});
 q.hf=i%6?flat():unit();if(metal::dot(q.hf,q.hr)>0)q.hf=-q.hf;q.hd=U(.11f,1100);q.hdist=U(20,3200);q.hfp=i%2?U(.01f,.3f):U(.01f,4.f);
 q.hc=metal::float4{U(0,1),U(0,1),U(0,1),floorf(U(-2,9))};if(i%5==0)q.sun.xyz=unit();
}
static void wall_edge(In&q,int i){           // axis aligned, so that the second reflection is (-x, y, z) and its sun factor is exactly z
 static const float y[]={0.f,0.f,1e-7f,-1e-7f,1e-3f,-1e-3f,-.3f,.3f},z[]={0.f,0.f,1e-7f,-1e-7f,1e-20f,.2f,.5f,.71f,.8f,.96f,.99f,.999f,-.6f};
 wall(q,1);q.sun.xyz=V{0,0,1};q.hf=V{1,0,0};float b=pick(z),a=i%2?pick(y):0.f;if(i%7==0)a=-0.f;if(i%11==0)b=-0.f;if(i%13==0)b=U(.6f,1.f);
 q.hr=V{-sqrtf(fmaxf(0.f,1.f-a*a-b*b)),a,b};
}
static void sea(In&q,int i){
 static const float f[]={.2f,.19f,90.f,0.f,-8.f,.195f,89.f,720.f,970.f,1340.f};
 q.mode=2;q.hd=U(6,9000);q.hr=unit();q.hr=metal::normalize(V{q.hr.x,-fabsf(q.hr.y)-.01f,q.hr.z});V at={2160+1730*U(-1.6f,1.6f),0,-2430+3370*U(-1.6f,1.6f)};if(i%3==0)at=V{2160+U(-800,800),0,-2430+U(-1500,1500)};
 q.ho=at-q.hr*q.hd;q.flag=i%2;if(i%4)q.fix=i%4==1?pick(f):U(-9,20);
}

int main(int c,char**v){
 bool dusk=atoi(v[1]);int N=atoi(v[2]);std::string set=v[3];int helper=atoi(v[4]);
 long all=0,diff=0,trace=0,byte=0,nfx=0,nfy=0,lost=0,edge[3]={},L[2][6]={},W[2][5]={};double worst=0;
 for(int k=5;k<c;k++)for(int i=0;i<N;i++){In q;base(q,i,dusk,(float)atof(v[k]));
  if(set=="wide"){q.p.x+=U(-2500,2500);q.p.z+=U(-4500,4500);}
  else if(set=="glint")glint(q);
  else if(set=="ridge"){q.optics_x=(float)(i%3-1);q.origin.w=(float)(i/3%2);}
  else if(set=="sentinel"){q.n=V{.6f,-.8f,0.f};q.dx=unit()*U(.01f,.5f);q.dy=unit()*U(.01f,.5f);}
  else if(set=="fp"){static const float f[]={.56f,.57f,.15f,.01f};q.dx=V{i%2?pick(f):U(.01f,.9f),0,0};q.dy=V{0,0,0};}
  else if(set=="period")period(q,i);
  else if(set=="glass_y")glass_y(q,i);
  else if(set=="glass_ulp"){q.eye.xyz=V{0,0,0};glass_y(q,i);near_limit(q,edge);}
  else if(set=="wall")wall(q,i);
  else if(set=="wall_edge")wall_edge(q,i);
  else if(set=="wall_period"){wall(q,i);period(q,i);q.night=i%7==0;}
  else if(set=="sea")sea(q,i);
  else if(set!="glass"&&set!="rest"){fprintf(stderr,"unknown set\n");return 2;}
  if(i%7==0&&q.mode==0&&set!="ridge")near_aircraft(q);
  g_miss=false;g_helper=false;Out x=ref(q);g_helper=helper==1;Out y=alt(q);g_helper=false;
  all++;bool eq=true,fx=true,fy=true,lsb=false;
  for(int j=0;j<4;j++){float a=x.c[j],b=y.c[j];eq&=!memcmp(&a,&b,4);fx&=(bool)std::isfinite(a);fy&=(bool)std::isfinite(b);
   if(std::isfinite(a)&&std::isfinite(b)){double e=fabs((double)a-(double)b);if(e>worst)worst=e;lsb|=lrintf(fminf(fmaxf(a,0.f),1.f)*255.f)!=lrintf(fminf(fmaxf(b,0.f),1.f)*255.f);}}
  diff+=!eq;nfx+=!fx;nfy+=!fy;lost+=fx&&!fy;byte+=lsb;trace+=x.t.trace!=y.t.trace;
  const Out*o[2]={&x,&y};for(int r=0;r<2;r++){for(int j=0;j<6;j++)L[r][j]+=o[r]->l[j];const Tally&t=o[r]->t;W[r][0]+=t.powers;W[r][1]+=t.sample;W[r][2]+=t.read;W[r][3]+=t.albedo;W[r][4]+=t.skyfrom;}
 }
 printf("{\"cases\":%ld,\"diff\":%ld,\"trace\":%ld,\"byte\":%ld,\"worst\":%g,\"nonfinite\":[%ld,%ld],\"lost\":%ld,\"edge\":[%ld,%ld,%ld]",all,diff,trace,byte,worst,nfx,nfy,lost,edge[0],edge[1],edge[2]);
 for(int r=0;r<2;r++)printf(",\"%s\":{\"leaf\":[%ld,%ld,%ld,%ld,%ld,%ld],\"pow\":%ld,\"sample\":%ld,\"read\":%ld,\"albedo\":%ld,\"sky_from\":%ld}",r?"X":"F",L[r][0],L[r][1],L[r][2],L[r][3],L[r][4],L[r][5],W[r][0],W[r][1],W[r][2],W[r][3],W[r][4]);
 printf("}\n");
}
