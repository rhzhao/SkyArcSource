// Runs the entry points of x2.metal on the CPU and writes the files `x2 check` would write.
// usage: run <fixture dir> <new out dir>
#include <cstring>
#include <fstream>
#include <string>
#include "../../cpu/shim.h"
template<class T,class S> inline T as_type(S s){static_assert(sizeof(T)==sizeof(S));T t;memcpy(&t,&s,sizeof t);return t;}
using namespace metal;
#include "../tmp/x2_cpu.inc"
using std::string; using std::vector; typedef long long ll;
static vector<char> load(string p){std::ifstream f(p,std::ios::binary);if(!f){fprintf(stderr,"%s\n",p.c_str());exit(2);}return vector<char>(std::istreambuf_iterator<char>(f),{});}
static const int W=128,H=96,N=W*H; static X2Params g; static vector<float> VB; static int T;
struct Tri{ll x[3],y[3],A;float w[3];const float*v[3];};
static Tri tri(int k){Tri t;for(int i=0;i<3;i++){const float*q=&VB[(k*3+i)*11];t.v[i]=q;t.w[i]=q[3];t.x[i]=llrint((double(q[0])/q[3]+1)*.5*W*256);t.y[i]=llrint((1-double(q[1])/q[3])*.5*H*256);}
  t.A=(t.x[1]-t.x[0])*(t.y[2]-t.y[0])-(t.y[1]-t.y[0])*(t.x[2]-t.x[0]);return t;}
static bool at(const Tri&t,int x,int y,float(&b)[3]){ll X=x*256+128,Y=y*256+128;bool in=t.A!=0;int s=t.A>0?1:-1;for(int i=0;i<3;i++){int j=(i+1)%3;ll dx=t.x[j]-t.x[i],dy=t.y[j]-t.y[i],e=dx*(Y-t.y[i])-dy*(X-t.x[i]);
  b[(i+2)%3]=float(double(e)/t.A);e*=s;dx*=s;dy*=s;in&=e>0||(e==0&&(dy<0||(dy==0&&dx>0)));}return in;}
static X2Vary vary(const Tri&t,int x,int y,float z=0){float b[3];at(t,x,y,b);float q[3],d=0;for(int i=0;i<3;i++){q[i]=b[i]/t.w[i];d+=q[i];}float o[7];for(int k=0;k<7;k++)o[k]=((q[0]*t.v[0][4+k]+q[1]*t.v[1][4+k])+q[2]*t.v[2][4+k])/d;
  return {float4{x+.5f,y+.5f,z,1},float3{o[0],o[1],o[2]},float4{o[3],o[4],o[5],o[6]}};}
static X2Vary open(const Tri&t,int x,int y){X2Vary a=vary(t,x,y);quad.value=a.local;quad.dx=(vary(t,x^1,y).local-a.local)*((x&1)?-1.f:1.f);quad.dy=(vary(t,x,y^1).local-a.local)*((y&1)?-1.f:1.f);quad.open=true;return a;}
static vector<int> owner(bool strict,bool later){vector<int> o(N,-1);vector<float> z(N,0);int n=T+(later?2:0);for(int k=0;k<n;k++){Tri t=tri(k);ll lx=*std::min_element(t.x,t.x+3),hx=*std::max_element(t.x,t.x+3),ly=*std::min_element(t.y,t.y+3),hy=*std::max_element(t.y,t.y+3);
  for(int y=std::max(0ll,(ly>>8)-1);y<=std::min<ll>(H-1,(hy>>8)+1);y++)for(int x=std::max(0ll,(lx>>8)-1);x<=std::min<ll>(W-1,(hx>>8)+1);x++){float b[3];if(!at(t,x,y,b))continue;float d=(b[0]*(.55f/t.w[0])+b[1]*(.55f/t.w[1]))+b[2]*(.55f/t.w[2]);int i=y*W+x;if(strict?d>z[i]:d>=z[i]){z[i]=d;o[i]=k;}}}return o;}
static float half(float x){return float(__fp16(x));} static float sn(float x){return float(lrintf(clamp(x,-1.f,1.f)*32767.f))/32767.f;}
static X2G24 rounded(X2G24 q){for(int i=0;i<4;i++)q.tint[i]=half(q.tint[i]);q.n=float2{sn(q.n.x),sn(q.n.y)};return q;}
static string out;static std::ofstream table;static int serial=0;
static uint32_t unorm(float4 c){uint32_t r=0;for(int i=0;i<4;i++)r|=uint32_t(lrintf(clamp(float(c[i]),0.f,1.f)*255.f))<<(8*i);return r;}
template<class P>static void write(string name,const vector<P>&p){char f[64];snprintf(f,64,"%02d-%s.raw",serial,name.c_str());std::ofstream(out+"/"+f,std::ios::binary).write((const char*)p.data(),p.size()*sizeof(P));table<<serial++<<","<<name<<","<<f<<","<<sizeof(P)<<","<<W<<","<<H<<",0\n";}
template<class F>static void forward(string name,const vector<int>&o,F f){vector<uint32_t> p(N);for(int i=0;i<N;i++)if(o[i]>=0){Tri t=tri(o[i]);X2Vary v=open(t,i%W,i/W);p[i]=unorm(o[i]>=T?x2_other(v):f(v));}quad.open=false;write(name,p);}
struct GB{vector<X2G60> a;vector<X2G24> b;vector<uint32_t> color;vector<char> mark;};
static GB store(const vector<int>&o,bool stale){GB r{vector<X2G60>(N),vector<X2G24>(N),vector<uint32_t>(N,0),vector<char>(N,0)};for(int i=0;i<N;i++)if(o[i]>=0){bool other=o[i]>=T;Tri t=tri(o[i]);X2Vary v=open(t,i%W,i/W);
  X2Out60 p=other?x2_other60(v):x2_store60(v,g);X2Out24 q=other?x2_other24(v):x2_store24(v,g);r.a[i]={p.a,p.b,p.c,p.d};r.b[i]=rounded({q.t,q.raw,q.tint,q.n});r.color[i]=unorm(p.scene);r.mark[i]=other?stale:1;}
  quad.open=false;return r;}
template<class F>static void screen(string name,const GB&b,F f){vector<uint32_t> p=b.color;for(int i=0;i<N;i++)if(b.mark[i]==1){X2Screen s{float4{i%W+.5f,i/W+.5f,0,1}};p[i]=unorm(f(i,s));}write(name,p);}
template<class F>static void words(string name,F f){vector<uint4> p(N,uint4{0,0,0,0});for(int i=0;i<N;i++)f(i,p[i]);write(name,p);}
static uint64_t fnv(const vector<char>&b){uint64_t h=0xcbf29ce484222325ull;for(size_t i=0;i<b.size();i+=8){uint64_t w=0;memcpy(&w,&b[i],std::min<size_t>(8,b.size()-i));h=(h^w)*0x100000001b3ull;}return h;}
int main(int c,char**v){string in=v[1];out=v[2];auto vb=load(in+"/vertices.bin"),pb=load(in+"/params.bin"),mb=load(v[3]);VB.resize(vb.size()/4);memcpy(VB.data(),vb.data(),vb.size());memcpy(&g,pb.data(),sizeof g);T=int(vb.size()/132)-2;
  table.open(out+"/arms.csv");table<<"index,arm,file,pixel_bytes,width,height,gpu_seconds\n";
  char s[600];snprintf(s,600,"key,value\nsource,CPU-shim\ndevice,none\nmode,check\nfast_math,false\nmetal_fnv,%016llx\nvertices_fnv,%016llx\nparams_fnv,%016llx\ngrid,1x1\n",fnv(mb),fnv(vb),fnv(pb));std::ofstream(out+"/platform.csv")<<s;
  auto o=owner(false,false),l=owner(false,true),k=owner(true,false);GB b=store(o,false),L=store(l,false),S=store(l,true),K=store(k,false);
  auto f=[&](X2Vary a){return x2_f(a,g);};auto r60=[&](const GB&b){return [&](int i,X2Screen s){return x2_resolve60(s,b.a[i],g);};};auto r24=[&](const GB&b){return [&](int i,X2Screen s){return x2_resolve24(s,b.b[i],g);};};
  forward("f",o,f);screen("x60",b,r60(b));screen("x24",b,r24(b));forward("f_attached",o,[&](X2Vary a){return x2_f_attached(a,g).scene;});forward("f_unlit",o,[&](X2Vary a){return x2_f_unlit(a);});
  screen("empty60",b,[&](int i,X2Screen s){return x2_empty60(s,b.a[i]);});screen("empty24",b,[&](int i,X2Screen s){return x2_empty24(s,b.b[i],g);});screen("x60_backed",b,r60(b));
  words("words_f",[&](int i,uint4&p){if(o[i]>=0){Tri t=tri(o[i]);p=x2_f_words(open(t,i%W,i/W),o[i]);}});quad.open=false;
  words("words_x60",[&](int i,uint4&p){if(b.mark[i])p=x2_words60({},b.a[i]);});words("words_x24",[&](int i,uint4&p){if(b.mark[i])p=x2_words24({float4{i%W+.5f,i/W+.5f,0,1}},b.b[i],g);});
  forward("later_f",l,f);screen("later_x60",L,r60(L));screen("later_x24",L,r24(L));screen("bad_stale60",S,r60(S));screen("bad_greater60",K,r60(K));screen("bad_rint60",b,[&](int i,X2Screen s){return x2_bad_rint60(s,b.a[i],g);});forward("f_again",o,f);
  std::ofstream(out+"/status.txt")<<"complete\n";}
