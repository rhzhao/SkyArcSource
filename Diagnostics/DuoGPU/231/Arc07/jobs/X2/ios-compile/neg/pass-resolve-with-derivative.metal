#include <metal_stdlib>
using namespace metal;
struct G{float4 a [[color(1)]];};
struct V{float4 p [[position]];};
fragment float4 f(V v [[stage_in]],G g){return float4(fwidth(g.a.xyz),1);}
