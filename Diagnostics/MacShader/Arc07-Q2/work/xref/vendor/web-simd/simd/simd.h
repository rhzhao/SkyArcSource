// Minimal Clang vector adapter for the game library. On macOS use Apple's
// SIMD header instead so the reference build is independent of this adapter.
#pragma once
#include <math.h>
#include <stddef.h>
typedef float simd_float3 __attribute__((ext_vector_type(3)));
typedef float simd_float4 __attribute__((ext_vector_type(4)));
typedef struct { simd_float4 vector; } simd_quatf;
#define OVERLOAD static inline __attribute__((overloadable))
static inline simd_float3 simd_make_float3(float x,float y,float z) {
    return (simd_float3){x,y,z};
}
static inline float simd_dot(simd_float3 a,simd_float3 b) {
    return a.x*b.x+a.y*b.y+a.z*b.z;
}
static inline simd_float3 simd_cross(simd_float3 a,simd_float3 b) {
    return a.yzx*b.zxy-a.zxy*b.yzx;
}
OVERLOAD float simd_length(simd_float3 a) { return sqrtf(simd_dot(a,a)); }
OVERLOAD float simd_length(simd_float4 a) { return sqrtf(simd_dot(a.xyz,a.xyz)+a.w*a.w); }
static inline simd_float3 simd_normalize(simd_float3 a) {return a/simd_length(a);}
OVERLOAD simd_quatf simd_quaternion(float x,float y,float z,float w) {
    return (simd_quatf){{x,y,z,w}};
}
OVERLOAD simd_quatf simd_quaternion(float a,simd_float3 axis) {
    simd_float3 xyz=axis*sinf(.5f*a);
    return simd_quaternion(xyz.x,xyz.y,xyz.z,cosf(.5f*a));
}
static inline simd_quatf simd_conjugate(simd_quatf q) {
    q.vector.xyz=-q.vector.xyz;
    return q;
}
static inline simd_float3 simd_act(simd_quatf q,simd_float3 v) {
    simd_float3 a=q.vector.xyz,t=2.f*simd_cross(a,v);
    return v+q.vector.w*t+simd_cross(a,t);
}
static inline simd_quatf simd_mul(simd_quatf a,simd_quatf b) {
    simd_float4 p=a.vector,q=b.vector;
    simd_float3 u=p.w*q.xyz+q.w*p.xyz+simd_cross(p.xyz,q.xyz);
    return simd_quaternion(u.x,u.y,u.z,p.w*q.w-simd_dot(p.xyz,q.xyz));
}
#undef OVERLOAD
