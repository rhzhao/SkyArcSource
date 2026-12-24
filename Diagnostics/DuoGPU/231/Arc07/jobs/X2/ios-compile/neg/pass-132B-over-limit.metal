#include <metal_stdlib>
using namespace metal;
struct O{float4 c0 [[color(0)]]; float4 c1 [[color(1)]]; float4 c2 [[color(2)]]; float4 c3 [[color(3)]]; float4 c4 [[color(4)]]; float4 c5 [[color(5)]]; float4 c6 [[color(6)]]; float4 c7 [[color(7)]]; };
struct I{float4 a [[color(0)]];};
fragment O f(){return O{};}
