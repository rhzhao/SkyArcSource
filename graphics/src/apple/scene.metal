// SkyArc native Apple scene shader (standalone MSL runtime source).
//
// Entry points:
//   sky_vs / sky_fs     fullscreen triangle (vertex_id 0..2), reverse-Z depth 0
//   world_vs / world_fs indexed Packed stream at buffer(0), stride 24
// Uniforms: Globals at buffer(1) for vertex and fragment stages.
// Define SKY_RT=1 to compile world_fs with a primitive_acceleration_structure at
// buffer(2): Metal ray-traced sun shadows and water reflections.
// Output is linear colour for a BGRA8Unorm_sRGB target.

#include <metal_stdlib>
using namespace metal;

#ifndef SKY_RT
#define SKY_RT 0
#endif

#if SKY_RT
#include <metal_raytracing>
using namespace metal::raytracing;
#endif

struct Globals {
    float4x4 vp;
    float4x4 inv_vp;
    float4x4 model;
    float4 eye;     // xyz camera, w seconds
    float4 sun;     // xyz to-sun (normalized), w intensity
    float4 params;  // x period 0 day 1 dusk 2 sunset 3 night, y kind, z quality, w 0
    float4 screen;  // xy target size
    float4 controls, tail_flap, gear;
};

struct Vertex {
    packed_float3 p;
    char4 n;
    uchar4 paint;
    float part;
};

constant float PI = 3.14159265;
constant float CLOUD_LO = 1450.0;
constant float CLOUD_HI = 2700.0;

// ---------------------------------------------------------------- noise

static inline float hash12(float2 p) {
    float3 p3 = fract(float3(p.xyx) * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.x + p3.y) * p3.z);
}

static inline float hash13(float3 p3) {
    p3 = fract(p3 * 0.1031);
    p3 += dot(p3, p3.zyx + 31.32);
    return fract((p3.x + p3.y) * p3.z);
}

static inline float ign(float2 px) {
    return fract(52.9829189 * fract(dot(px, float2(0.06711056, 0.00583715))));
}

static inline float vnoise(float2 p) {
    float2 i = floor(p);
    float2 f = fract(p);
    float2 u = f * f * (3.0 - 2.0 * f);
    float a = hash12(i);
    float b = hash12(i + float2(1, 0));
    float c = hash12(i + float2(0, 1));
    float d = hash12(i + float2(1, 1));
    return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}

static inline float fbm(float2 p, int oct) {
    const float2x2 m = float2x2(float2(1.6, 1.2), float2(-1.2, 1.6));
    float s = 0.0, a = 0.5;
    for (int i = 0; i < oct; i++) {
        s += a * vnoise(p);
        p = m * p + float2(17.1, 3.7);
        a *= 0.5;
    }
    return s;
}

static inline float hg(float c, float g) {
    float g2 = g * g;
    return (1.0 - g2) / (4.0 * PI * pow(max(1.0 + g2 - 2.0 * g * c, 1e-4), 1.5));
}

// ---------------------------------------------------------------- lighting context

struct Light {
    float3 sun;
    float3 sunCol;
    float3 moon;
    float3 moonCol;
    float3 skyAmb;
    float3 gndAmb;
    float day;
    float set;
    float night;
    float lamp;
    float exposure;
    float time;
    float coverage;
    int quality;
};

static Light make_light(constant Globals& g) {
    Light L;
    float ls = length(g.sun.xyz);
    L.sun = ls > 1e-5 ? g.sun.xyz / ls : float3(0, 1, 0);
    float period = g.params.x;
    // Night shares the dusk direction in Dev but has no direct sunlight.
    if (period >= 2.5 || g.sun.w <= 1e-4) L.sun.y = -0.3;
    float h = L.sun.y;
    L.time = g.eye.w;
    L.quality = int(clamp(g.params.z + 0.5, 0.0, 2.0));

    // Sun transmittance through the atmosphere (Kasten-Young air mass).
    float e = max(h, 0.0);
    float elev = asin(clamp(h, -1.0, 1.0)) * 57.29578;
    float airmass = 1.0 / (e + 0.50572 * pow(max(elev, 0.0) + 6.07995, -1.6364));
    float3 T = exp(-float3(0.10, 0.17, 0.32) * airmass);
    float inten = max(g.sun.w, 0.0);
    L.sunCol = float3(1.0, 0.97, 0.93) * 3.2 * T * inten * smoothstep(-0.035, 0.03, h);

    L.set = smoothstep(-0.22, 0.02, h);
    L.day = smoothstep(0.04, 0.42, h);
    float periodNight = smoothstep(2.5, 3.0, period);
    float n0 = 1.0 - smoothstep(-0.18, 0.06, h);
    L.night = max(n0, periodNight * (1.0 - L.day));
    float periodLamp = period < 0.5 ? 0.0 : (period < 1.5 ? 0.45 : (period < 2.5 ? 0.7 : 1.0));
    L.lamp = max(1.0 - smoothstep(-0.05, 0.25, h), periodLamp * (1.0 - 0.85 * L.day));

    L.moon = normalize(float3(-L.sun.x * 0.6 + 0.25, 0.42 + 0.35 * saturate(-h), -L.sun.z * 0.6 + 0.35));
    L.moonCol = float3(0.055, 0.075, 0.125) * L.night;

    float3 aDay = float3(0.28, 0.38, 0.56) * mix(1.0, inten, 0.5);
    float3 aSet = float3(0.19, 0.14, 0.17);
    float3 aNight = float3(0.010, 0.014, 0.028);
    L.skyAmb = mix(mix(aNight, aSet, L.set), aDay, L.day);
    L.gndAmb = L.skyAmb * float3(0.36, 0.32, 0.26) + L.sunCol * 0.035 * e;

    L.exposure = mix(mix(4.5, 1.3, L.set * L.set), 1.0, L.day);
    L.coverage = mix(mix(0.40, 0.52, L.set), 0.46, L.day) + 0.04 * sin(L.time * 0.0021);
    return L;
}

// ---------------------------------------------------------------- sky

static float3 sky_base(float3 d, thread const Light& L) {
    float y = d.y;
    float yc = max(y, 0.0);
    float cs = dot(d, L.sun);
    float2 hd = d.xz + float2(1e-5, 0.0);
    float2 hs = L.sun.xz + float2(1e-5, 0.0);
    float side = 0.5 + 0.5 * dot(normalize(hd), normalize(hs));

    float3 day = mix(float3(0.075, 0.205, 0.54), float3(0.56, 0.69, 0.86), exp(-yc * 4.2));
    day += float3(0.16, 0.15, 0.13) * exp(-yc * 28.0);

    float3 hset = mix(float3(0.30, 0.26, 0.42), float3(1.40, 0.56, 0.19), pow(side, 3.0));
    float3 set = mix(float3(0.06, 0.09, 0.23), hset, exp(-yc * 3.2));
    set += hset * 0.45 * exp(-yc * 16.0);
    // Below the horizon twilight cools to blue and dims.
    float tw = smoothstep(-0.14, 0.02, L.sun.y);
    set = mix(mix(float3(0.035, 0.05, 0.13), float3(0.16, 0.12, 0.20), exp(-yc * 3.0)) + hset * 0.25 * exp(-yc * 12.0), set, tw) * mix(0.45, 1.0, tw);

    float3 night = mix(float3(0.0016, 0.0030, 0.0080), float3(0.0085, 0.012, 0.023), exp(-yc * 3.5));
    night += float3(0.030, 0.017, 0.007) * L.lamp * exp(-yc * 9.0) * 0.25;

    float3 c = mix(mix(night, set, L.set), day, L.day);
    float mie = hg(cs, 0.78) * 0.10 + hg(cs, 0.35) * 0.06;
    c += L.sunCol * mie * (0.35 + 0.65 * exp(-yc * 2.0));
    c += L.moonCol * hg(dot(d, L.moon), 0.85) * 0.08;
    if (y < 0.0) {
        c *= mix(0.4, 1.0, exp(y * 7.0));
    }
    return c;
}

static float cloud_den(float3 p, float t, float cov, int oct) {
    float2 q = p.xz * 0.00042 + float2(t * 0.0035, t * 0.0012);
    float b = fbm(q, oct);
    float h = saturate((p.y - CLOUD_LO) / (CLOUD_HI - CLOUD_LO));
    float prof = smoothstep(0.0, 0.16, h) * (1.0 - smoothstep(0.38, 1.0, h));
    float d = (b - (1.0 - cov) - (1.0 - prof) * 0.28) * 3.2;
    return saturate(d);
}

// rgb = in-scattered light, a = transmittance
static float4 clouds(float3 ro, float3 d, thread const Light& L, float jitter, float maxT) {
    float t0, t1;
    if (abs(d.y) < 1e-4) {
        if (ro.y < CLOUD_LO || ro.y > CLOUD_HI) return float4(0, 0, 0, 1);
        t0 = 0.0;
        t1 = maxT;
    } else {
        float ta = (CLOUD_LO - ro.y) / d.y;
        float tb = (CLOUD_HI - ro.y) / d.y;
        t0 = max(min(ta, tb), 0.0);
        t1 = min(max(ta, tb), maxT);
    }
    if (t1 <= t0 || t0 > 60000.0) return float4(0, 0, 0, 1);
    t1 = min(t1, t0 + 9000.0);

    int steps = L.quality == 0 ? 8 : (L.quality == 1 ? 14 : 24);
    int oct = 3 + L.quality;
    float dt = (t1 - t0) / float(steps);
    float t = t0 + dt * jitter;
    float cs = dot(d, L.sun);
    float phase = (mix(hg(cs, 0.62), hg(cs, -0.18), 0.35)) * 4.0 * PI;
    float Tr = 1.0;
    float3 acc = float3(0.0);
    for (int i = 0; i < steps; i++) {
        float3 p = ro + d * t;
        float den = cloud_den(p, L.time, L.coverage, oct);
        if (den > 0.003) {
            float dl = cloud_den(p + L.sun * 220.0, L.time, L.coverage, max(oct - 1, 2));
            float od = dl * 1.8;
            if (L.quality >= 2) od += cloud_den(p + L.sun * 620.0, L.time, L.coverage, 2) * 1.2;
            float beer = exp(-od);
            float powder = 1.0 - exp(-den * 6.0);
            float hf = saturate((p.y - CLOUD_LO) / (CLOUD_HI - CLOUD_LO));
            float3 sunL = L.sunCol * beer * phase * mix(0.55, 1.0, powder) * 1.25;
            float3 amb = L.skyAmb * (0.5 + 0.8 * hf) * mix(0.35, 1.25, L.set) + L.moonCol * 0.18
                       + float3(0.05, 0.03, 0.015) * L.lamp * (1.0 - hf) * 0.12;
            float a = 1.0 - exp(-den * dt * 0.012);
            acc += Tr * a * (sunL + amb);
            Tr *= 1.0 - a;
            if (Tr < 0.03) break;
        }
        t += dt;
    }
    float fade = exp(-t0 * 0.000042);
    return float4(acc * fade, 1.0 - (1.0 - Tr) * fade);
}

static float cloud_shadow(float3 p, thread const Light& L) {
    if (L.sun.y < 0.03) return 1.0;
    float t = (2000.0 - p.y) / L.sun.y;
    if (t < 0.0) return 1.0;
    float d = cloud_den(p + L.sun * t, L.time, L.coverage, 3);
    return mix(1.0, exp(-d * 4.0), 0.85);
}

static float3 sky_full(float3 d, thread const Light& L, float3 eye, float jitter, bool withClouds) {
    float3 c = sky_base(d, L);
    float y = d.y;
    if (y > -0.03) {
        float cs = dot(d, L.sun);
        float disk = smoothstep(0.99991, 0.99996, cs);
        float limb = 0.6 + 0.4 * smoothstep(0.99991, 0.999985, cs);
        c += L.sunCol * disk * limb * 60.0 * smoothstep(-0.02, 0.0, y);

        if (L.night > 0.01 && y > 0.0) {
            float3 sd = d * 420.0;
            float3 cell = floor(sd);
            float hs = hash13(cell);
            if (hs > 0.9962) {
                float3 o = 0.2 + 0.6 * float3(hash13(cell + 7.1), hash13(cell + 3.3), hash13(cell + 1.7));
                float r = length(fract(sd) - o);
                float b = (1.0 - smoothstep(0.0, 0.24, r)) * (0.35 + 0.65 * (hs - 0.9962) / 0.0038);
                b *= 0.7 + 0.3 * sin(L.time * 2.7 + hs * 913.0);
                float3 tint = mix(float3(0.75, 0.85, 1.0), float3(1.0, 0.86, 0.7), hash13(cell + 5.9));
                c += tint * b * 0.32 * L.night * smoothstep(0.0, 0.18, y);
            }
            float cm = dot(d, L.moon);
            if (cm > 0.9997) {
                float md = smoothstep(0.99982, 0.99987, cm);
                float3 off = (d - L.moon) * 3000.0;
                float crater = 0.72 + 0.28 * fbm(off.xz + off.y, 3);
                c += float3(0.92, 0.94, 1.0) * 0.55 * md * crater * L.night;
            }
        }
    }
    if (withClouds) {
        float4 cl = clouds(eye, d, L, jitter, 80000.0);
        c = c * cl.a + cl.rgb;
    }
    return c;
}

// ---------------------------------------------------------------- fog & output

static float3 apply_fog(float3 c, float3 p, float3 eye, thread const Light& L) {
    float3 v = p - eye;
    float dist = length(v);
    if (dist < 1e-3) return c;
    float3 d = v / dist;
    const float H = 650.0;
    float ye = max(eye.y, -20.0);
    float yp = max(p.y, -20.0);
    float dy = yp - ye;
    float fe = exp(-ye / H);
    float fp = exp(-yp / H);
    float avg = abs(dy) > 0.5 ? H * (fe - fp) / dy : 0.5 * (fe + fp);
    float dens = mix(mix(0.000065, 0.000068, L.set), 0.000045, L.day);
    float od = dist * (dens * avg + 0.000012);
    float f = 1.0 - exp(-od);
    float3 fd = normalize(float3(d.x, max(d.y, 0.0) * 0.35 + 0.015, d.z));
    // Downward views through a short air column should keep local contrast.
    float horizon = smoothstep(-0.55, 0.06, d.y);
    float3 veil = mix(L.skyAmb, sky_base(fd, L), mix(0.15, 1.0, horizon));
    return mix(c, veil, f);
}

static float3 aces(float3 x) {
    return saturate((x * (2.51 * x + 0.03)) / (x * (2.43 * x + 0.59) + 0.14));
}

static float4 finish(float3 c, float2 px, thread const Light& L) {
    c = aces(max(c, 0.0) * L.exposure);
    // Dither in perceptual space so gradients stay band-free on the 8-bit target.
    float3 s = pow(c, float3(1.0 / 2.2));
    s += (hash12(px) + hash12(px + 17.31) - 1.0) / 255.0;
    return float4(pow(saturate(s), float3(2.2)), 1.0);
}

// ---------------------------------------------------------------- BRDF helpers

static float ggx(float3 N, float3 V, float3 Ld, float rough, float f0) {
    float3 H = normalize(V + Ld);
    float nh = saturate(dot(N, H));
    float nl = saturate(dot(N, Ld));
    float nv = max(dot(N, V), 1e-3);
    float a = rough * rough;
    float a2 = a * a;
    float dd = nh * nh * (a2 - 1.0) + 1.0;
    float D = a2 / (PI * dd * dd);
    float k = a * 0.5;
    float G = (nl / (nl * (1.0 - k) + k)) * (nv / (nv * (1.0 - k) + k));
    float F = f0 + (1.0 - f0) * pow(1.0 - saturate(dot(H, V)), 5.0);
    return D * G * F / (4.0 * nv + 1e-4);
}

static float3 ambient(float3 N, thread const Light& L) {
    return L.skyAmb * (0.55 + 0.45 * N.y) + L.gndAmb * (0.5 - 0.5 * N.y);
}

static float3 shade(float3 alb, float3 N, float3 V, thread const Light& L, float vis,
                    float rough, float f0, float ao) {
    float ndl = saturate(dot(N, L.sun));
    float3 c = alb * (L.sunCol * ndl * vis + ambient(N, L) * ao + L.moonCol * saturate(dot(N, L.moon)));
    c += L.sunCol * min(ggx(N, V, L.sun, rough, f0), 40.0) * vis;
    return c;
}

// ---------------------------------------------------------------- water

static float3 water_normal(float2 xz, float t, float dist, float scale, int quality) {
    float2 g = float2(0.0);
    float lam = 42.0 * scale;
    float s = 0.055;
    float2 dir = normalize(float2(0.8, 0.6));
    int waves = 6 + quality * 2;
    const float2x2 rot = float2x2(float2(0.4536, 0.8912), float2(-0.8912, 0.4536));
    for (int i = 0; i < waves; i++) {
        float k = 2.0 * PI / lam;
        float w = sqrt(9.81 * k);
        float ph = dot(dir, xz) * k - w * t + float(i) * 1.7;
        float fade = saturate(1.0 - dist / (lam * 22.0));
        g += dir * (s * cos(ph)) * fade;
        lam *= 0.61;
        s *= 0.8;
        dir = rot * dir;
    }
    if (quality > 0) {
        float fadeN = saturate(1.0 - dist / 260.0);
        float2 q = xz * 0.6 + float2(t * 0.35, -t * 0.22);
        float e = 0.15;
        float n0 = vnoise(q);
        g += float2(vnoise(q + float2(e, 0)) - n0, vnoise(q + float2(0, e)) - n0) / e * 0.025 * fadeN;
    }
    return normalize(float3(-g.x, 1.0, -g.y));
}

// ---------------------------------------------------------------- sky pass

struct SkyOut {
    float4 pos [[position]];
    float2 ndc;
};

vertex SkyOut sky_vs(uint vid [[vertex_id]]) {
    float2 uv = float2(float((vid << 1) & 2), float(vid & 2));
    SkyOut o;
    o.ndc = uv * 2.0 - 1.0;
    o.pos = float4(o.ndc, 0.0, 1.0);  // reverse Z: far plane at depth 0
    return o;
}

fragment float4 sky_fs(SkyOut in [[stage_in]], constant Globals& g [[buffer(1)]]) {
    Light L = make_light(g);
    // Reverse-Z far clip w is zero. Its xyz gives a direction, not a point.
    float3 d = normalize((g.inv_vp * float4(in.ndc, 0.0, 1.0)).xyz);
    float3 c = sky_full(d, L, g.eye.xyz, ign(in.pos.xy), true);
    return finish(c, in.pos.xy, L);
}

// ---------------------------------------------------------------- world pass

struct WorldOut {
    float4 pos [[position]];
    float3 wp;
    float3 n;
    float4 paint;
    float part [[flat]];
};

static float2 rotate2(float2 v, float a) {
    return float2(cos(a)*v.x-sin(a)*v.y,sin(a)*v.x+cos(a)*v.y);
}
// Same hinges, actuator coordinates and wheel travel as the Dev mesh.
static void articulate(thread float3 &p,thread float3 &n,float part,constant Globals& g){
    float w=abs(p.x);
    if(part>=20.0) return;
    if(part==15.0){
        float2 pivot=float2(-0.012,5.52);
        float a=p.x>0.0?g.tail_flap.y:g.tail_flap.x;
        p.yz=rotate2(p.yz-pivot,a)+pivot;n.yz=rotate2(n.yz,a);
    }else if(part>=3.0 && part<9.0){
        int i=(int(part)-3)/2;
        float side=i==0?0.0:(i==1?-1.0:1.0);
        float3 pivot=float3(side*1.7,-0.27,i==0?-5.13:1.02);
        float fold=1.0-smoothstep(0.015,0.985,g.controls.w);
        float stroke=g.gear[i]+0.213*fold*fold-(i==0?0.1:0.0);
        float len=i==0?1.43:1.33;
        p-=pivot;
        if((int(part)-3)%2==1){
            float a=-g.gear.w/(i==0?0.3:0.4);
            p.yz=rotate2(p.yz+float2(len,0.0),a)+float2(stroke-len,0.0);
            n.yz=rotate2(n.yz,a);
        }else p.y*=1.0-stroke/len;
        if(i==0){p.yz=rotate2(p.yz,1.74*fold);n.yz=rotate2(n.yz,1.74*fold);}
        else{p.xy=rotate2(p.xy,-side*1.89*fold);n.xy=rotate2(n.xy,-side*1.89*fold);}
        p+=pivot;p.y+=(i==0?0.204:0.087)*fold;
    }else if(part==11.0 || part==12.0){
        bool nose=part==12.0;
        float2 pin=float2(sign(p.x)*(nose?0.399:0.655),nose?-0.59:-0.675);
        float a=sign(p.x)*(nose?1.24:-0.834)*smoothstep(0.002,0.32,g.controls.w);
        p.xy=rotate2(p.xy-pin,a)+pin;n.xy=rotate2(n.xy,a);
    }else if(p.y>0.8 && w>1.68 && p.z>4.59+0.317*p.y){
        float a=0.283*g.controls.z*smoothstep(0.8,1.14,p.y);
        float2 hinge=float2(sign(p.x)*(1.415+0.521*p.y),4.59+0.317*p.y);
        p.xz=rotate2(p.xz-hinge,a)+hinge;n.xz=rotate2(n.xz,a);
    }else if(w>2.23 && abs(p.y)<0.4){
        float edge=4.52-(w-1.33)*0.17;
        float hinge=edge-(1.0-0.112*(w-1.3))*1.97;
        if(p.z>hinge && p.z<=edge+0.15){
            float droop=smoothstep(0.25,1.0,g.controls.w)*(1.0-smoothstep(4.8,6.6,w));
            float command=p.x>0.?g.tail_flap.w:g.tail_flap.z;
            float a=smoothstep(2.23,2.86,w)*clamp(command+0.113*droop*(1.0-saturate(abs(command)/0.4363323)),-0.4363323,0.4363323);
            float2 pin=float2(-0.051*(w-4.5),hinge);
            p.yz=rotate2(p.yz-pin,a)+pin;n.yz=rotate2(n.yz,a);
        }
    }
}

vertex WorldOut world_vs(uint vid [[vertex_id]],
                         const device Vertex* vb [[buffer(0)]],
                         constant Globals& g [[buffer(1)]]) {
    Vertex v = vb[vid];
    float3 p = float3(v.p);
    float3 n = float3(v.n.xyz) / 127.0;
    int kind = int(g.params.y + 0.5);
    if (kind == 3) {
        if (g.screen.z < 0.5) articulate(p,n,v.part,g);
        p = (g.model * float4(p, 1.0)).xyz;
        n = (g.model * float4(n, 0.0)).xyz;
    } else if (kind == 2) {
        // Gentle canopy sway, stronger higher up the crown.
        float ph = hash12(floor(p.xz * 0.25)) * 6.2831;
        float sway = sin(g.eye.w * 1.3 + ph) * 0.05 + sin(g.eye.w * 2.9 + ph * 1.7) * 0.02;
        p.xz += float2(sway, sway * 0.6) * saturate(n.y * 0.5 + 0.5);
    }
    WorldOut o;
    o.pos = g.vp * float4(p, 1.0);
    o.wp = p;
    float ln = length(n);
    o.n = ln > 1e-6 ? n / ln : float3(0, 1, 0);
    float3 rgb = float3(v.paint.xyz) / 255.0;
    o.paint = float4(rgb * rgb, float(v.paint.w));
    o.part = v.part;
    return o;
}

#if SKY_RT
static float rt_occluded(float3 o, float3 d, float maxd, primitive_acceleration_structure accel) {
    ray r;
    r.origin = o;
    r.direction = d;
    r.min_distance = 0.02;
    r.max_distance = maxd;
    intersector<triangle_data> isect;
    isect.accept_any_intersection(true);
    intersection_result<triangle_data> h = isect.intersect(r, accel);
    return h.type != intersection_type::none ? 1.0 : 0.0;
}

static float3 rt_reflect(float3 o, float3 d, float3 eye, float3 fallback, thread const Light& L,
                         primitive_acceleration_structure accel) {
    ray r;
    r.origin = o;
    r.direction = d;
    r.min_distance = 0.05;
    r.max_distance = 6000.0;
    intersector<triangle_data> isect;
    intersection_result<triangle_data> h = isect.intersect(r, accel);
    if (h.type == intersection_type::none) return fallback;
    float3 hp = o + d * h.distance;
    float3 alb = mix(float3(0.13, 0.15, 0.10), float3(0.30, 0.28, 0.25), smoothstep(4.0, 30.0, hp.y));
    float3 c = alb * (L.skyAmb * 0.85 + L.sunCol * 0.35 * saturate(L.sun.y) + L.moonCol * 0.5);
    float lit = step(0.72, hash13(floor(hp * float3(0.33, 0.3, 0.33))));
    c += float3(1.0, 0.62, 0.30) * lit * L.lamp * 0.9 * smoothstep(2.0, 6.0, hp.y);
    return apply_fog(c, hp, eye, L);
}
#endif

fragment float4 world_fs(WorldOut in [[stage_in]],
                         constant Globals& g [[buffer(1)]],
                         bool front [[front_facing]]
#if SKY_RT
                         , primitive_acceleration_structure accel [[buffer(2)]]
#endif
                         ) {
    Light L = make_light(g);
    int kind = int(g.params.y + 0.5);
    float3 eye = g.eye.xyz;
    float3 p = in.wp;
    float3 toEye = eye - p;
    float dist = max(length(toEye), 1e-3);
    float3 V = toEye / dist;
    float3 N = normalize(in.n);
    float part = in.part;
    float3 alb = max(in.paint.rgb, 0.0);
    float jit = ign(in.pos.xy);
    bool water = kind == 4 || (kind == 0 && abs(part - 7.0) < 0.25);

    if (kind != 0 && kind != 4 && dot(N, V) < 0.0) N = -N;
    (void)front;

    // Sun visibility: clouds always, plus traced geometry shadows when available.
    float vis = cloud_shadow(p, L);
#if SKY_RT
    if (g.sun.w > 1e-4 && L.sun.y > 0.0 && vis > 0.02 && dot(N, L.sun) > 0.0) {
        float3 jd = float3(jit, ign(in.pos.yx + 13.0), fract(jit * 7.31)) - 0.5;
        float3 sd = normalize(L.sun + jd * 0.012);
        float bias = 0.08 + dist * 0.0004;
        if (g.params.y == 0.0) bias += (1.0 - saturate(N.y)) * clamp(dist * 0.005, 2.0, 32.0);
        vis *= 1.0 - rt_occluded(p + N * bias, sd, 5000.0, accel);
    }
#endif

    float3 c;
    if (water) {
        bool sea = kind == 4;
        float3 Nw = water_normal(p.xz, L.time, dist, sea ? 1.0 : 0.25, L.quality);
        if (!sea) Nw = normalize(mix(float3(0, 1, 0), Nw, 0.55));
        float nv = max(dot(Nw, V), 0.0);
        float3 R = reflect(-V, Nw);
        R.y = abs(R.y) + 0.004;
        R = normalize(R);
        float3 refl = sky_base(R, L);
        float4 cl = clouds(p, R, L, jit, 40000.0);
        refl = refl * cl.a + cl.rgb;
#if SKY_RT
        if (L.quality >= 1) refl = rt_reflect(p + float3(0, 0.05, 0), R, eye, refl, L, accel);
#endif
        float F = 0.02 + 0.98 * pow(1.0 - nv, 5.0);
        float3 deep = sea ? float3(0.004, 0.030, 0.042) : max(alb * 0.25, float3(0.006, 0.022, 0.018));
        float3 scatterTint = sea ? float3(0.02, 0.16, 0.14) : float3(0.03, 0.10, 0.06);
        float3 body = deep * (L.skyAmb * 1.4 + L.sunCol * 0.35 * saturate(L.sun.y));
        float crest = saturate(Nw.y < 0.999 ? (1.0 - Nw.y) * 12.0 : 0.0);
        body += scatterTint * L.sunCol * pow(saturate(dot(-V, L.sun) * 0.5 + 0.5), 3.0) * (0.04 + 0.25 * crest);
        c = mix(body, refl, F);
        float rough = clamp(0.055 + dist * 0.000028, 0.055, 0.32);
        c += L.sunCol * min(ggx(Nw, V, L.sun, rough, 0.02), 80.0) * vis;
        c += float3(0.7, 0.8, 1.0) * L.moonCol * min(ggx(Nw, V, L.moon, rough + 0.05, 0.02), 30.0) * 6.0;
        if (sea) {
            float foam = smoothstep(0.80, 0.95, fbm(p.xz * 0.045 + L.time * float2(0.02, 0.011), 3))
                       * smoothstep(0.004, 0.03, 1.0 - Nw.y) * saturate(1.0 - dist / 1500.0);
            c = mix(c, float3(0.8) * (L.skyAmb + L.sunCol * saturate(L.sun.y)) * 0.9, foam * 0.6);
        }
        // Night: warm city glow scattered on the surface near the horizon.
        c += float3(0.02, 0.012, 0.005) * L.lamp * F * 0.5;
    } else if (kind == 0) {
        float fade = saturate(1.0 - dist / 2500.0);
        float n1 = fbm(p.xz * 0.018, 4);
        float n2 = vnoise(p.xz * 0.33);
        alb *= 0.82 + 0.36 * n1;
        alb *= mix(1.0, 0.88 + 0.24 * n2, fade);
        float slope = 1.0 - N.y;
        float rock = smoothstep(0.26, 0.5, slope + (n1 - 0.5) * 0.18);
        alb = mix(alb, float3(0.22, 0.205, 0.19) * (0.8 + 0.4 * n2), rock * 0.7);
        alb *= mix(0.72, 1.0, smoothstep(0.25, 2.2, p.y));
        // Micro relief from the noise gradient for close terrain.
        if (fade > 0.0) {
            float e = 0.6;
            float2 q = p.xz * 0.33;
            float gx = vnoise(q + float2(e, 0)) - n2;
            float gz = vnoise(q + float2(0, e)) - n2;
            N = normalize(N + float3(-gx, 0.0, -gz) * 0.35 * fade);
        }
        float ao = 0.75 + 0.25 * n1;
        c = shade(alb, N, V, L, vis, mix(0.9, 0.45, smoothstep(0.48, 0.76, alb.b)), 0.03, ao);
    } else if (kind == 1) {
        float3 T = normalize(float3(-N.z, 0.0, N.x) + float3(1e-5, 0.0, 0.0));
        float u = dot(p, T);
        float2 cuv = float2(u / 3.1, p.y / 3.4);
        float2 fw = fwidth(cuv);
        float2 f = fract(cuv);
        float2 cell = floor(cuv);
        bool facade = abs(N.y) < 0.35;
        float grime = 0.85 + 0.3 * vnoise(float2(u, p.y) * 0.4);
        alb *= grime;
        float3 wall = shade(alb, N, V, L, vis, 0.75, 0.04, 0.9);
        c = wall;
        if (facade) {
            float win = smoothstep(0.10, 0.16, f.x) * (1.0 - smoothstep(0.84, 0.90, f.x))
                      * smoothstep(0.20, 0.27, f.y) * (1.0 - smoothstep(0.82, 0.88, f.y));
            float far = smoothstep(0.15, 0.45, max(fw.x, fw.y));
            win = mix(win, 0.42, far);
            float seed = hash13(float3(cell, floor(dot(N.xz, float2(3.0, 7.0)))) + floor(p.xzx * 0.02));
            float3 R = reflect(-V, N);
            float F = 0.04 + 0.96 * pow(1.0 - saturate(dot(N, V)), 5.0);
            float3 glass = float3(0.03, 0.04, 0.05) * ambient(N, L) + sky_base(R, L) * mix(0.25, 1.0, F);
            glass += L.sunCol * min(ggx(N, V, L.sun, 0.06, 0.04), 60.0) * vis;
            float litFrac = mix(0.08, 0.38, L.lamp);
            float lit = step(seed, litFrac) * smoothstep(0.0, 0.3, L.lamp);
            float3 warm = mix(float3(1.0, 0.58, 0.26), float3(1.0, 0.80, 0.55), hash12(cell + 3.1));
            float3 lamp = mix(warm, float3(0.70, 0.82, 1.0), step(0.82, hash12(cell + 9.7)));
            float3 emit = lamp * lit * (0.25 + 0.5 * hash12(cell + 5.3));
            float3 emitAvg = float3(1.0, 0.68, 0.38) * litFrac * 0.16 * smoothstep(0.0, 0.3, L.lamp);
            emit = mix(emit, emitAvg, far) * mix(0.5, 1.0, L.night);
            c = mix(wall, glass + emit, win);
        } else if (N.y > 0.65) {
            c *= 0.9 + 0.2 * vnoise(p.xz * 0.15);
        }
        c += alb * float3(0.05, 0.034, 0.018) * L.lamp;
    } else if (kind == 2) {
        float v = hash13(floor(p * 0.5));
        alb *= 0.78 + 0.44 * v;
        float wrap = saturate((dot(N, L.sun) + 0.45) / 1.45);
        float ao = 0.55 + 0.45 * saturate(N.y * 0.5 + 0.5);
        float trans = pow(saturate(dot(-V, L.sun)), 4.0) * 0.45;
        c = alb * (L.sunCol * (wrap * 0.85 + trans) * vis + ambient(N, L) * ao
                   + L.moonCol * saturate(dot(N, L.moon)));
        c += L.sunCol * min(ggx(N, V, L.sun, 0.45, 0.03), 4.0) * vis * 0.5;
    } else {
        // Aircraft: clear-coated paint with sharp glints; very dark paint is canopy glass.
        float luma = dot(alb, float3(0.2126, 0.7152, 0.0722));
        bool canopy = luma < 0.03;
        float3 R = reflect(-V, N);
        float F = 0.04 + 0.96 * pow(1.0 - saturate(dot(N, V)), 5.0);
        float3 env = sky_base(R, L);
        c = shade(alb, N, V, L, vis, canopy ? 0.05 : 0.38, 0.04, 1.0);
        c += env * F * (canopy ? 1.0 : 0.55);
        c += L.sunCol * min(ggx(N, V, L.sun, 0.09, 0.05), 120.0) * vis * (canopy ? 1.0 : 0.6);
    }

    c = apply_fog(c, p, eye, L);
    // Clouds between the camera and the surface (only when the segment crosses the layer).
    float lo = min(eye.y, p.y), hi = max(eye.y, p.y);
    if (hi > CLOUD_LO && lo < CLOUD_HI) {
        float4 cl = clouds(eye, -V, L, jit, dist);
        c = c * cl.a + cl.rgb;
    }
    return finish(c, in.pos.xy, L);
}
