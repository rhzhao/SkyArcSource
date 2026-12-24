// Minimal CPU stand-in for the MSL subset used by kovik_pane / kovik_rooms (FP32).
#pragma once
#include <cmath>
#include <cstdint>
#include <cstring>
namespace metal {
struct float2 { float x, y;
  float2() : x(0), y(0) {} explicit float2(float s) : x(s), y(s) {}
  float2(float a, float b) : x(a), y(b) {} };
struct float3 { float x, y, z;
  float3() : x(0), y(0), z(0) {} explicit float3(float s) : x(s), y(s), z(s) {}
  float3(float a, float b, float c) : x(a), y(b), z(c) {} };
struct float4 { float x, y, z, w;
  float4() : x(0), y(0), z(0), w(0) {}
  float4(float a, float b, float c, float d) : x(a), y(b), z(c), w(d) {}
  float4(float2 a, float2 b) : x(a.x), y(a.y), z(b.x), w(b.y) {}
  float2 xy() const { return {x, y}; } float2 zw() const { return {z, w}; } };
inline float2 xz(const float3& v) { return {v.x, v.z}; }
#define V2OP(op) inline float2 operator op(float2 a, float2 b){return {a.x op b.x, a.y op b.y};} \
  inline float2 operator op(float2 a, float s){return {a.x op s, a.y op s};} \
  inline float2 operator op(float s, float2 a){return {s op a.x, s op a.y};}
#define V3OP(op) inline float3 operator op(float3 a, float3 b){return {a.x op b.x, a.y op b.y, a.z op b.z};} \
  inline float3 operator op(float3 a, float s){return {a.x op s, a.y op s, a.z op s};} \
  inline float3 operator op(float s, float3 a){return {s op a.x, s op a.y, s op a.z};}
V2OP(+) V2OP(-) V2OP(*) V2OP(/) V3OP(+) V3OP(-) V3OP(*) V3OP(/)
inline float2 operator-(float2 a){return {-a.x,-a.y};}
inline float floor(float a){return std::floor(a);} inline float2 floor(float2 a){return {std::floor(a.x),std::floor(a.y)};}
inline float fract(float a){return a-std::floor(a);} inline float2 fract(float2 a){return {fract(a.x),fract(a.y)};}
inline float abs(float a){return std::fabs(a);} inline float2 abs(float2 a){return {std::fabs(a.x),std::fabs(a.y)};}
inline float clamp(float v,float a,float b){return std::fmin(std::fmax(v,a),b);}
inline float2 clamp(float2 v,float2 a,float2 b){return {clamp(v.x,a.x,b.x),clamp(v.y,a.y,b.y)};}
inline float saturate(float v){return clamp(v,0.f,1.f);}
inline float smoothstep(float e0,float e1,float x){float t=clamp((x-e0)/(e1-e0),0.f,1.f);return t*t*(3.f-2.f*t);}
inline float2 smoothstep(float2 e0,float2 e1,float2 x){return {smoothstep(e0.x,e1.x,x.x),smoothstep(e0.y,e1.y,x.y)};}
inline float mix(float a,float b,float t){return a+(b-a)*t;}
inline float3 mix(float3 a,float3 b,float t){return a+(b-a)*t;}
inline float fma(float a,float b,float c){return std::fma(a,b,c);}
inline float3 fma(float3 a,float3 b,float3 c){return {std::fma(a.x,b.x,c.x),std::fma(a.y,b.y,c.y),std::fma(a.z,b.z,c.z)};}
inline float dot(float2 a,float2 b){return a.x*b.x+a.y*b.y;}
inline float2 normalize(float2 a){float r=1.f/std::sqrt(dot(a,a));return a*r;}
namespace access { struct sample {}; }
template<class T, class A> struct texture2d {};
struct sampler {};
}
// Deterministic stand-in for the texture noise (identical for both variants).
inline float noise(metal::float2 p, metal::texture2d<float, metal::access::sample>, metal::sampler) {
  uint32_t a; float fx = p.x * 0.731f + p.y * 1.917f; std::memcpy(&a, &fx, 4);
  a ^= a >> 16; a *= 0x7feb352dU; a ^= a >> 15; a *= 0x846ca68bU; a ^= a >> 16;
  return (a & 0xffffff) / 16777216.0f;
}
