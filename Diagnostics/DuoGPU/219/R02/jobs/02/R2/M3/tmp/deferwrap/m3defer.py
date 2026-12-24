import sys, importlib.util; sys.dont_write_bytecode=True
_s=importlib.util.spec_from_file_location("m3r2core", "/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/jobs/02/R2/M3/patch.py"); _P=importlib.util.module_from_spec(_s); _s.loader.exec_module(_P)
BEGIN=_P.BEGIN; END=_P.END
def block(src, building_light_fn="building_light"):
    return _P.block(src, building_light_fn, defer_air=True)
def inject(src, building_light_fn="building_light"):
    if _P.BEGIN in src: return src
    fn=_P.function(src,"Bounce scene_ray"); at=src.index(fn)+len(fn)
    return src[:at+1]+"\n"+block(src)+src[at+1:]
def transform(src, mode="on"):
    out=inject(src)
    return _P._rewire(out,_P._WATER) if mode in ("on","sea") else out
