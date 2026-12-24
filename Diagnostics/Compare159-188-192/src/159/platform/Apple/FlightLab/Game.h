#pragma once
#include <stdint.h>
typedef struct {
    uint32_t width, height, flags, preset, seek;
    float dt, pitch, roll, yaw, throttle, pan, tilt, tapX, tapY;
    uint32_t economy, drone;
    float climb;
    uint32_t period; // 0 unchanged, 1 day, 2 dusk, 3 night, 4 sunset
} ArcInput;
typedef struct {
    uint32_t status, tick, preset, camera, pressed, mode, pages;
    float speed, altitude, mach, throttle, gear, bank, load, power, climb;
} ArcInfo;
// Main thread. The view owns the layer and must outlive the game.
void *arcgame_open(void *metalLayer, uint32_t width, uint32_t height, ArcInput initial);
// Poll without consuming input. 2 loading, 1 ready, 0 failed.
uint32_t arcgame_ready(void *handle);
ArcInfo arcgame_draw(void *handle, ArcInput input);
void arcgame_close(void *handle);

#include <TargetConditionals.h>
// Spatial upscale only. Borrowed until the next game call.
typedef struct { void *queue, *color; } ArcFXFrame;
#if TARGET_OS_IOS
ArcInfo arcgame_draw_fx(void *handle, ArcInput input, ArcFXFrame *frame);
uint32_t arcgame_gpu_us(const void *handle);
#endif
#if TARGET_OS_SIMULATOR && TARGET_OS_IOS
uint64_t arcgame_metric(uint32_t index);
#endif
#if TARGET_OS_VISION
uint32_t arcvr_action(float ox,float oy,float oz,float dx,float dy,float dz);
// Only used by visionOS. Serial calls. Borrowed Metal textures remain owned
// by this handle and are only sampled on the command queue passed at open.
typedef struct { void *color, *depth; } LayerTextures;
void *arcvr_open(void *queue, uint32_t width,uint32_t height);
// views is seatFromHead followed by (headFromEye, projection) for each eye.
// These are column-major float4x4 matrices. out has count writable slots.
ArcInfo arcvr_render(void *handle, ArcInput input, const void *views, uint32_t count, uint32_t advance, LayerTextures *out);
void arcvr_close(void *handle);
#endif

void arc_lab_observe(void *,void *,void *,double);
void arc_lab_committed(void *);
void arc_lab_missed(int32_t);

void arc_lab_composite(void *);
