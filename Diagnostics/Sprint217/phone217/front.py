import ctypes as c,subprocess,sys
from pathlib import Path
from time import sleep
p=Path(__file__).resolve().parent
exe=str(p/'build/MacOSX/SkyArc Apple.app/Contents/MacOS/SkyArcApple')
appkit=c.CDLL("/System/Library/Frameworks/AppKit.framework/AppKit")
objc=c.CDLL('/usr/lib/libobjc.A.dylib')
ptr=c.c_void_p
def func(fn, ret, *args):
 return c.CFUNCTYPE(ret,*args)((fn,objc))
get=func('objc_getClass',ptr,c.c_char_p)
sel=func('sel_registerName',ptr,c.c_char_p)
for k in range(int(sys.argv[1])):
 for line in subprocess.check_output(['ps','-axo','pid=,command=']).decode(errors='ignore').splitlines():
  if not line.strip():continue
  vals=line.split(None,1)
  if len(vals)!=2 or not vals[1].startswith(exe+' --quality 1 --'):continue
  app=func('objc_msgSend',ptr,ptr,ptr,c.c_int)(get(b'NSRunningApplication'),sel(b'runningApplicationWithProcessIdentifier:'),int(vals[0]))
  if app and not func('objc_msgSend',c.c_bool,ptr,ptr)(app,sel(b'isActive')):
   print(vals[0],func('objc_msgSend',c.c_bool,ptr,ptr,c.c_ulong)(app,sel(b'activateWithOptions:'),3),flush=True)
 if (p/'simcheck.log').exists():break
 sleep(3)
