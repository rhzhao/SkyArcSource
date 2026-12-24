#include <metal_stdlib>
using namespace metal;
struct O{float4 a [[color(1)]]; float4 b [[color(1)]];};
fragment O f(){return O{};}
