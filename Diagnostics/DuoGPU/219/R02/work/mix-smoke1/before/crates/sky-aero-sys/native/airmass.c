#include "airmass.h"
#include <math.h>

// Geometric MSL height -> geopotential metres (US Standard Atmosphere 1976).
// Nonstandard temperatures offset the entire column. Integrate each layer
// hydrostatically instead of leaving pressure at the dry standard value.
AeroAtmosphereState sky_local_air(const AeroAircraftModel *m, float height) {
    if (m->skyProfile == 0)
        return aero_atmosphere_isa_with_offset(height, m->isaTempOffsetK, m->ambientWindWorld);

    const double r = 6356766., gas = 287.05287, g = 9.80665;
    const double z = fmin(47000., fmax(-500., height));
    const double h = r * z / (r + z);
    const double top[] = {11000., 20000., 32000., 47000.};
    const double lapse[] = {-.0065, 0., .001, .0028};
    double t = 288.15 + m->isaTempOffsetK, p = 101325., bottom = 0.;
    for (unsigned i = 0; i < 4; ++i) {
        double dh = fmin(h, top[i]) - bottom;
        double upper = t + dh * lapse[i];
        p *= lapse[i] == 0. ? exp(-g * dh / (gas * t))
                            : pow(upper / t, -g / (gas * lapse[i]));
        t = upper;
        if (h <= top[i]) break;
        bottom = top[i];
    }
    // Local, unsaturated approximation. RH is already attenuated with
    // altitude by the weather sampler. The column pressure is dry.
    double vapour = 0.;
    if (m->skyHumidity > 0.f) {
        double c = t - 273.15;
        vapour = fmin(.08 * p, m->skyHumidity * 611.2 * exp(17.62 * c / (243.12 + c)));
    }
    double rho = ((p - vapour) / gas + vapour / 461.5) / t;
    return (AeroAtmosphereState) {
        .temperatureK = t, .pressurePa = p, .densityKgM3 = rho,
        .speedOfSoundMps = sqrt(1.4 * p / rho),
        .densityRatioSigma = rho / 1.225, .pressureRatioDelta = p / 101325.,
        .tempRatioTheta = t / 288.15,
        .dynamicViscosityPaS = 1.458e-6 * t * sqrt(t) / (t + 110.4),
        .windVelocityWorld = m->ambientWindWorld, .skySectionFlow = true
    };
}

// Normal-shock pitot total/static pressure at M >= 1 for dry air.
// Split out the quadratic dependence for conditioning at high M.
static double pitot(double m) {
    double m2 = m * m;
    return 166.92158009316827 * m2 / pow(7. - 1. / m2, 2.5);
}

float sky_calibrated_speed(float mach, float pressure) {
    if (!(mach > 0.f && pressure > 0.f)) return 0.f;
    double m = mach;
    double ratio = (pressure / 101325.) *
                   (m <= 1. ? expm1(3.5 * log1p(.2 * m * m)) : pitot(m) - 1.);
    // Invert impact pressure at standard sea level, choosing the branch
    // by pressure rather than true Mach. log1p/expm1 retain taxi resolution.
    if (ratio <= 0.892929158737854)
        return 340.293988 * sqrt(5. * expm1(log1p(ratio) * (2. / 7.)));
    double lo = 1., hi = fmax(2., m * 1.1);
    for (unsigned n = 0; n < 25; ++n) {
        double mid = (lo + hi) * .5;
        if (pitot(mid) < 1. + ratio) lo = mid;
        else hi = mid;
    }
    return 340.293988 * ((lo + hi) * .5);
}

static float ramp(float x) {
    x = fminf(1.f, fmaxf(0.f, x));
    return x * x * (3.f - 2.f * x);
}

// Compressed six-second game sequence. The governor supplies the day's
// idle target. Before lightoff the fan spins but there is no combustion.
void sky_start_phase(AeroThruster *engine, float ambientK, unsigned tick) {
    float progress = (float)tick / 720.f;
    float crank = ramp(progress / .33f);
    float burn = ramp((progress - .33f) / .67f);
    float spool = ramp((progress - .12f) / .88f);
    float heat = ramp((progress - .33f) / .49f);
    engine->n2CorePct *= .32f * crank + .68f * burn;
    engine->n1FanPct *= spool;
    engine->currentSpool *= burn;
    engine->egtCelsius = (ambientK - 273.15f) * (1.f - heat) + heat * engine->egtCelsius;
    engine->afterburnerRatio = 0.f;
    engine->flamedOut = burn == 0.f;
}
