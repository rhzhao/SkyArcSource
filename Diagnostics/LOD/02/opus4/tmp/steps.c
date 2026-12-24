// lod_want and lod_choose of review9 against a plain count per step, on the CPU, strict IEEE single precision.
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#pragma STDC FP_CONTRACT OFF
enum { STEPS = 48 };
static float relaxed(unsigned k, float g) { g = fminf(g, 2e4f); for (unsigned i = 0; i < k; i++) g /= 1.05f; return g; }
static int fine(float e, float a, float g) { return e == 0.f || e * g / a <= 1.f; }
static unsigned first(float e, float a, const float* g) { unsigned lo = 0, hi = STEPS; while (lo < hi) { unsigned m = (lo + hi) / 2; if (fine(e, a, g[m])) hi = m; else lo = m + 1; } return lo; }
static float rnd(void) { return (float)drand48(); }
int main(void) {
  float asked[] = {INFINITY, 1e30f, 1e6f, 2.1e4f, 2e4f, 19999.f, 3000.f, 1500.f, 500.f, 1.f, 1e-20f, 1e-44f, 0.f};
  long bad_gain = 0, bad_mono = 0, bad_count = 0, tested = 0;
  for (unsigned q = 0; q < sizeof asked / 4; q++) {
    float g[STEPS]; long step[STEPS + 1] = {0}, plain[STEPS] = {0};
    for (unsigned s = 0; s < STEPS; s++) { g[s] = relaxed(1, s ? g[s - 1] : asked[q]); float d = relaxed(s + 1, asked[q]); bad_gain += memcmp(&d, &g[s], 4) != 0; }
    for (int i = 0; i < 400000; i++) {
      float e = powf(10, rnd() * 9 - 5), a = 0.55f + powf(10, rnd() * 5), pa = 0.55f + powf(10, rnd() * 5), pe = e * (1 + rnd() * 5);
      int r = i % 16; if (r == 0) e = 0; if (r == 1) pe = INFINITY; if (r == 2) e = pe = INFINITY; if (r == 3) e = pe = 0;
      if (r == 4) e = a / g[i % STEPS]; if (r == 5) pe = pa / g[i % STEPS]; // right on an edge
      if (r > 8) pa = a;
      int n = 3 * (1 + i % 128); tested++;
      for (unsigned s = 1; s < STEPS; s++) bad_mono += fine(e, a, g[s - 1]) && !fine(e, a, g[s]);
      unsigned from = first(e, a, g), to = first(pe, pa, g);
      if (from < to) { step[from] += n; step[to] -= n; }
      for (unsigned s = 0; s < STEPS; s++) if (fine(e, a, g[s]) && !fine(pe, pa, g[s])) plain[s] += n;
    }
    long n = 0; for (unsigned s = 0; s < STEPS; s++) { n += step[s]; bad_count += n != plain[s]; }
  }
  printf("clusters %ld, gains that differ %ld, not monotonic %ld, steps with another count %ld\n", tested, bad_gain, bad_mono, bad_count);
}
