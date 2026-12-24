import ctypes as c,plistlib
cg=c.CDLL('/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics')
cf=c.CDLL('/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation')
def call(fn,ty,*args):
 fn.restype=ty
 return fn(*args)
a=call(cg.CGWindowListCopyWindowInfo,c.c_void_p,1,0)
p=call(cf.CFPropertyListCreateData,c.c_void_p,None,c.c_void_p(a),100,0,None)
raw=call(cf.CFDataGetBytePtr,c.c_void_p,c.c_void_p(p))
for w in plistlib.loads(c.string_at(raw,call(cf.CFDataGetLength,c.c_long,c.c_void_p(p)))):
 if 'skyarc' in w['kCGWindowOwnerName'].lower(): print(w['kCGWindowNumber'],w['kCGWindowOwnerPID'],w['kCGWindowBounds'])
