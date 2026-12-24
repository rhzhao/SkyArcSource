import sys, importlib.util
sys.dont_write_bytecode = True
_s = importlib.util.spec_from_file_location("m3core_shore_gate_removed", '/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/02/R7/M3/patch.py')
_P = importlib.util.module_from_spec(_s); _s.loader.exec_module(_P)
BEGIN, END = _P.BEGIN, _P.END
MUT = ('(!(water_1) || ((p_20.y + (_e72.x * r_3.y)) > (p_20.y + 0.26)))', '(true)')
def block(src, building_light_fn="building_light"):
    b = _P.block(src, building_light_fn)
    if MUT is not None:
        assert b.count(MUT[0]) == 1, "mutation anchor"
        b = b.replace(MUT[0], MUT[1], 1)
    return b
def inject(src, building_light_fn="building_light"):
    if BEGIN in src:
        return src
    fn = _P.function(src, "Bounce scene_ray"); at = src.index(fn) + len(fn)
    return src[:at + 1] + "\n" + block(src) + src[at + 1:]
def transform(src, mode="on"):
    out = inject(src)
    return _P._rewire(out, _P._WATER) if mode in ("on", "sea") else out
