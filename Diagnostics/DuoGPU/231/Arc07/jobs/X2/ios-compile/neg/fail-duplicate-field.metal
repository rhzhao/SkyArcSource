#include <metal_stdlib>
using namespace metal;
struct O{float4 a [[color(1)]]; float4 a [[color(2)]];};
fragment O f(){return O{};}
