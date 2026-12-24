import ctypes as c,sys,time
cg=c.CDLL('/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics')
cg.CGEventCreateKeyboardEvent.restype=c.c_void_p
for key in sys.argv[2:]:
 for press in (1,0):
  event=cg.CGEventCreateKeyboardEvent(None,int(key),press)
  cg.CGEventPostToPid(int(sys.argv[1]),c.c_void_p(event))
  time.sleep(.1)
