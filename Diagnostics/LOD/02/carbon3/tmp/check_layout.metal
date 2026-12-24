#include "/Volumes/SkyArcStorage/Diagnostics/LOD/02/review7/lod01.metal"

static_assert(sizeof(Cluster) == 64, "Cluster size");
static_assert(sizeof(Cut) == 112, "Cut size");
static_assert(sizeof(Group) == 32, "Group size");
static_assert(sizeof(Draw) == 20, "Draw size");
static_assert(sizeof(Fit) == 236, "Fit size");
static_assert(sizeof(Fit) <= 256, "Fit buffer room");
static_assert(__builtin_offsetof(Fit, gain) == 0, "Fit.gain offset");
static_assert(__builtin_offsetof(Fit, wanted) == 4, "Fit.wanted offset");
static_assert(__builtin_offsetof(Fit, again) == 8, "Fit.again offset");
static_assert(__builtin_offsetof(Fit, picks) == 20, "Fit.picks offset");
static_assert(__builtin_offsetof(Fit, one) == 32, "Fit.one offset");
static_assert(__builtin_offsetof(Fit, step) == 44, "Fit.step offset");
