import os,sys,verify as v
b=v.patch.frozen(os.environ['A'])
v.patch.LIBS=['hardware']
c=v.compile_cpu
def probe(unit,name,fast):
 if not fast:return
 for opts in sys.argv[1:]:
  code=unit
  print(opts,flush=True)
  if 'r' in opts:
   i=code.index('F5Air f5_air_part(');j=code.index('Bounce f5_air_shade(')
   geom=code[i:j].replace('F5Air','Bounce').replace('const _mslBufferSizes& _buffer_sizes\n) {','const _mslBufferSizes& _buffer_sizes, F5Air& payload\n) {').replace('return Bounce {d_9, _e87.y, id_1, o, r, sun_1};','payload = F5Air {d_9, _e87.y, id_1, o, r, sun_1};\n    return Bounce {d_9, {}, metal::make3(0.0f), 1.0f};').replace('nativeVehicle, _buffer_sizes);','nativeVehicle, _buffer_sizes, payload);')
   code=code[:i]+geom+code[j:]
   code=code.replace('air = f5_flying(p_20, r_3, air, g, vehicleColors, nativeVehicle, _buffer_sizes);','f5_flying(p_20, r_3, hit_3, g, vehicleColors, nativeVehicle, _buffer_sizes, air);')
  if 't' in opts:
   code=code.replace('F5Air best_1,','const F5Air& best_1,')
  if 'b' in opts:
   code=code.replace('float3 origin;','float3 origin;')
  for x,y in [('p','f5_air_part('),('f','f5_flying('),('s','f5_air_shade(')]:
   if x.upper() in opts:
    for typename in ['Bounce','F5Air']:
     code=code.replace('\n'+typename+' '+y,'\n__attribute__((always_inline)) '+typename+' '+y)
  try:c(code,name,fast)
  except AssertionError:pass
v.compile_cpu=probe
v.cpu_winner(b,v.variants(b,v.patch.transform_deferred)[1],v.module(os.environ['D']+'/jobs/02/R1/M3/patch.py'))
