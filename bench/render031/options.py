"""Runtime switches of the bench-only copies, recorded with the run metadata."""
def options(env,out):
 if 'MAC_FULL' in env:
  assert env['MAC_FULL']=='1'
  env.pop('SKYARC_MOBILE_BUDGET',None)
 if 'GEOMODE' in env:
  mode=env['GEOMODE'];assert mode in ('observe','off','skip')
  assert env.get('OCCMODE','off')=='off'and 'DEPTH05'not in env
  if mode=='skip':
   import pathlib
   d=pathlib.Path('/Volumes/SkyArcStorage/Diagnostics/Metal217')
   token='geo'+env.get('GEO_SEG','2048')+'_'+env.get('GEO_MINGAP','1024')+('_mac'if env.get('MAC_FULL')else'')
   assert not (d/'NO_GEO_SKIP').exists() and (d/'tickets'/token).exists(),token
  env['SKYARC_GEO05']=mode
  if mode=='observe' or env.get('GEO_LOG')=='1':env['SKYARC_GEO05_OUT']=str(out)
  for k in ['SEG','GROUP','MINGAP','QUERY','AUDIT']:
   if 'GEO_'+k in env:env['SKYARC_GEO05_'+k]=env['GEO_'+k]
 if 'OCCMODE' in env:
  assert env['OCCMODE'] in ['observe','skip','off']
  if env.get('OCCTERRAIN','off') not in ('observe','off'):raise ValueError("terrain exclusions are observation-only")
  if env['OCCMODE']=='skip':assert env.get('OCCTERRAIN','off')=='off'
  env.update(SKYARC_OCC05=env['OCCMODE'],SKYARC_OCC05_TERRAIN=env.get('OCCTERRAIN','off'))
  if env.get('OCCLOG','0')=='1' or env['OCCMODE']=='observe':env['SKYARC_OCC05_OUT']=str(out)
 for k in ('HILL08','HILL08_BLOCK','HILL08_SLOPE','HILL08_TOL','HILL08_SHORE','HILL08_CREST','DEPTH05'):
  if k in env:env['SKYARC_'+k]=env[k]
 if 'DEPTH05' in env:env['SKYARC_DEPTH05_OUT']=str(out)
def require(env,out):
 log=(out/'log').read_text()
 assert 'MISJUDGE' not in log
 if env.get('GEOMODE')in ('observe','skip'):
  assert 'GEO05 summary' in log and 'poisoned false' in log
  assert 'in_flight 0' in log and 'unverified_probes 0' in log and 'misjudged 0' in log
 if env.get('MAC_FULL'):
  assert 'MAC217 mobile_budget=false' in log and 'hardware RT' in log and '8772752 triangles' in log,log[:600]
 if env.get('SS07') and 'SS07_FAIL' not in env and env.get('EXE')!='skyLight1':
  if 'SS07 ready=true' not in log:raise ValueError("no proof grid in log")
  assert 'SS07 bypass' not in log and 'SS07 invalid' not in log and 'hardware RT' in log
 if 'HILL08' in env:
  assert ('HILL08 relief proxy ON' in log)==(env['HILL08']=='1') and 'HILL08 relief proxy OFF' not in log
