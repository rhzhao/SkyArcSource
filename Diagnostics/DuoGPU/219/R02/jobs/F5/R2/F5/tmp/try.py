import os,sys,verify as v
b=v.patch.frozen(os.environ['A'])
v.patch.LIBS=['hardware']
c=v.compile_cpu
def probe(unit,name,fast):
 if not fast:return
 for opts in sys.argv[1:]:
  code=unit
  print(opts,flush=True)
  for x,y in [('p','F5Air f5_air_part('),('f','F5Air f5_flying('),('s','Bounce f5_air_shade('),('w','Bounce f5_water_scene(')]:
   if x in opts: code=code.replace(y,'__attribute__((noinline)) '+y)
   if x.upper() in opts:code=code.replace(y,'__attribute__((always_inline)) '+y)
  try:c(code,name,fast)
  except AssertionError:pass
v.compile_cpu=probe
v.cpu_winner(b,v.variants(b,v.patch.transform_deferred)[1],v.module(os.environ['D']+'/jobs/02/R1/M3/patch.py'))
