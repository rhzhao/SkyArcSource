// Added after fix/host.h, only in units that need it. Probes store a value and change no arithmetic in the source.
extern float g_probe[32];
static inline void P(int i,float v){g_probe[i]=v;}
static inline void P3(int i,metal::float3 v){g_probe[i]=v.x;g_probe[i+1]=v.y;g_probe[i+2]=v.z;}
// The last mix of facade_glass written so that the compiler has no choice: one rounding (fused) or two (plain).
static inline metal::float3 tail_fused(metal::float3 a,metal::float3 b,float t){metal::float3 r;for(int i=0;i<3;i++)r[i]=__builtin_fmaf(b[i]-a[i],t,a[i]);return r;}
static inline metal::float3 tail_plain(metal::float3 a,metal::float3 b,float t){metal::float3 r;for(int i=0;i<3;i++){volatile float p=(b[i]-a[i])*t;r[i]=a[i]+p;}return r;}
