"""Parse the whole generated library as C++ through the shim. Catches typos and wrong
signatures in X2 text; it is NOT a Metal compile (address spaces, attributes, limits unchecked)."""
import re, subprocess, sys
from pathlib import Path
import gen
H = Path(__file__).resolve().parent
for n in ('daylight', 'clear_dusk'):
    t = (H/f'out/x2_{n}.metal').read_text()
    t = t[t.index('struct _mslBufferSizes'):]
    t = re.sub(r'\s*\[\[[^\]]*\]\]', '', t)
    t = re.sub(r'^(fragment|vertex) ', 'inline ', t, flags=re.M)
    t = re.sub(r'#define LOOP_IS_BOUNDED.*', '#define LOOP_IS_BOUNDED {}', t)
    p = H/f'tmp/syntax_{n}.cpp'
    p.write_text('#include "../cpu/shim.h"\nnamespace metal{inline void discard_fragment(){} inline float asin(float x){return ::asinf(x);} '
      'template<class T,int n=N_<T>::n> inline float distance(T a,T b){return length(a-b);} '
      'template<class T,int n=N_<T>::n> inline T refract(T i,T m,float e){return i;} inline float2 dfdx(float2 v){return v;} '
      'inline float2 fwidth(float2 v){return v;} inline float fwidth(float v){return v;} inline float mkuint(float v){return v;} }\n' + gen.cpp(t))
    r = subprocess.run(['clang++','-std=c++20','-fsyntax-only','-w','-ferror-limit=0',str(p)], capture_output=True, text=True)
    e = [l for l in r.stderr.splitlines() if 'error:' in l]
    lines = p.read_text().splitlines(); start = next(i for i, l in enumerate(lines) if 'X2 begin' in l)
    x2 = [l for l in e if int(l.split(':')[1]) > start]
    print(n, 'errors total', len(e), 'in X2 text', len(x2)); print('\n'.join((e[:12] + x2[:12])))
