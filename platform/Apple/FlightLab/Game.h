#pragma once
#include <stdint.h>
typedef struct {
    uint32_t width, height, flags, preset, seek;
    float dt, pitch, roll, yaw, throttle, pan, tilt, tapX, tapY;
} ArcInput;
typedef struct {
    uint32_t status, tick, preset, camera, pressed, mode, pages;
    float speed, altitude, mach, throttle, gear, bank, load, power;
} ArcInfo;
// Main thread. The view owns the layer and must outlive the game.
void *arcgame_open(void *metalLayer, uint32_t width, uint32_t height);
ArcInfo arcgame_draw(void *handle, ArcInput input);
void arcgame_close(void *handle);
