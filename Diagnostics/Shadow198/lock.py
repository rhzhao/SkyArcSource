import subprocess,json,runpy,sys
dev=runpy.run_path('platform/Apple/install-duo.py')['duo']()[0]
def state():
 out=subprocess.check_output(['xcrun','devicectl','device','info','lockState','--device',dev,'--timeout','12','--quiet','--json-output','-'])
 return json.loads(out)['result']
if __name__=='__main__':print(state())
