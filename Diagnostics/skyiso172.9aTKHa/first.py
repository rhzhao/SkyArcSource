import runpy,subprocess,sys,json,time,pathlib
t=pathlib.Path(__file__).resolve().parent
tool=runpy.run_path('platform/Apple/install-duo.py')
for n in range(121):
 try:
  d,udid=tool['duo']()
  obj=json.loads(tool['output']('xcrun','devicectl','device','info','lockState','--device',d,'--timeout','8','--quiet','--json-output','-'))['result']
  if obj.get('passcodeRequired') is False:
   assert tool['device_build'](d)=='172'
   print('172 ready',flush=True);break
 except (subprocess.SubprocessError,RuntimeError):pass
 time.sleep(5)
else:sys.exit('Locked')
for label,opts in [('A1',['stages']),('A2',['city']),('A3',['timing','--shot','41'])]:
 with (t/(label+'.log')).open('w') as f:
  r=subprocess.run(['python3','platform/Apple/duo-flight.py',*opts,'--output',str(t/'baseline'/label)],stdout=f,stderr=subprocess.STDOUT)
 print('A 172',label,r.returncode,flush=True)
 if r.returncode:break
