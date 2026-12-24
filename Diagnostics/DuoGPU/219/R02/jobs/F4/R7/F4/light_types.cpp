namespace metal {
struct float4x4 {float4 value;float4 operator*(float4) const {return value;}};
float4 v4(float x,float y,float z,float w){return {x,y,z,w};}
float4 v4(float2 v,float z,float w){return {v.x,v.y,z,w};}
float3 cross(float3 a,float3 b){return a.yzx*b.zxy-a.zxy*b.yzx;}
float dot(float4 a,float4 b){return dot(a.xyz,b.xyz)+a.w*b.w;}
float3 max(float3 a,float3 b){return {std::max(a.x,b.x),std::max(a.y,b.y),std::max(a.z,b.z)};}
float3 mix(float3 a,float3 b,float3 t){return a+(b-a)*t;}
float rsqrt(float v){return 1.f/std::sqrt(v);}
float3 exp(float3 a){return {std::exp(a.x),std::exp(a.y),std::exp(a.z)};}
float4 sqrt(float4 v){return {std::sqrt(v.x),std::sqrt(v.y),std::sqrt(v.z),std::sqrt(v.w)};}
float4 sin(float4 v){return {std::sin(v.x),std::sin(v.y),std::sin(v.z),std::sin(v.w)};}
float4 cos(float4 v){return {std::cos(v.x),std::cos(v.y),std::cos(v.z),std::cos(v.w)};}
template<typename T,access A> struct depth2d {
    float level; int* taps; unsigned w=512,h=512;
    unsigned get_width() const {return w;}
    unsigned get_height() const {return h;}
    float sample_compare(sampler,float2,float) const {
        int i=(*taps)++;
        if(level==2.f) return i==0?1.f:0.f;
        return level;
    }
};
}
using Depth=metal::depth2d<float,access::sample>;
