// Added only to the host fixture. Read immutable analytic FP32 texel values.
// U/V conversion uses numeric vector conversion, never integer bit reinterpretation.
using uint2 = uint __attribute__((ext_vector_type(2)));
int2 i2(int x,int y){return {x,y};}
int2 i2(int x){return {x,x};}
int2 i2(float2 a){return __builtin_convertvector(a,int2);}
uint2 u2(uint x,uint y){return {x,y};}
uint2 u2(int2 a){return __builtin_convertvector(a,uint2);}
float2 v2(uint2 a){return __builtin_convertvector(a,float2);}
float4 v4(float a,float b,float c,float d){return {a,b,c,d};}
float2 clamp(float2 a,float2 l,float2 h){return {clamp(a.x,l.x,h.x),clamp(a.y,l.y,h.y)};}
float2 floor(float2 p){return {floorf(p.x),floorf(p.y)};}
bool all(int2 v){return v.x && v.y;}
struct level {explicit level(float x){REQUIRE(x==0.f);}};
static uint grid=3073,rev=1,reads=0;
static float fixedHeight=-1;
template<class T,access A> struct texture2d {
    uint get_width(int=0){return grid;}
    uint get_height(int=0){return grid;}
    float4 read(uint2 p,int lod){
        REQUIRE(lod==0 && p.x<grid && p.y<grid);
        ++reads;
        uint hash=(p.x*73856093u)^(p.y*19349663u)^(rev*83492791u);
        float h=fixedHeight<0?float(hash%18501)*.1f:fixedHeight;
        return {h,0,0,1};
    }
    template<class U> float4 sample(U,float2 p,level){
        return {fract(p).x*.51f+fract(p).y*.49f,0,0,1};
    }
};
