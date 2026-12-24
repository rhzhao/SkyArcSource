"""Read only the local desktop lock bit. Never request credentials or change it."""
import ctypes as c
lib=c.CDLL('/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics')
def fn(n,r,*a):
 f=getattr(lib,n)
 f.restype=r;f.argtypes=a;return f
def locked():
 p=c.c_void_p
 session=fn('CGSessionCopyCurrentDictionary',p)()
 if not session:return True
 key=fn('CFStringCreateWithCString',p,p,c.c_char_p,c.c_uint32)(None,b'CGSSessionScreenIsLocked',0x8000100)
 val=fn('CFDictionaryGetValue',p,p,p)(session,key)
 return bool(val and fn('CFBooleanGetValue',c.c_bool,p)(val))
if __name__=='__main__':print(locked())
