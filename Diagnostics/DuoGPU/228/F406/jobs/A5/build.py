import sys,difflib,hashlib,json
from pathlib import Path
P=Path(__file__).resolve().parent; sys.path.insert(0,str(P)); import candidate as c
F=Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/227/OldTown/R2'); out={}
for l in c.PINS:
    s=(F/(l+'.metal')).read_text(); t=c.transform(s,l); assert t==c.transform(s,l)
    (P/(l+'.metal')).write_text(t)
    d=list(difflib.unified_diff(s.splitlines(True),t.splitlines(True),'F/'+l,'A5/'+l)); (P/(l+'.diff')).write_text(''.join(d))
    bad={'append':(s+' ',l),'twice':(t,l),'cross':(s,'clear_dusk' if l=='daylight' else 'daylight'),'other_lib':(s,'night'),'anchor':(s.replace('float _e228','float _e22x'),l),'empty':('',l)}
    r={}
    for k,(x,y) in bad.items():
        try: c.transform(x,y); r[k]='ACCEPTED'
        except ValueError as e: r[k]=str(e)
    # anchors alone, without the pin
    for k,x in {'edit_twice':t,'edit_dup':s.replace('float _e228 = noise(','float _e228 = noise(0);float _e228 = noise('),'edit_gone':s.replace('float _e274 = fbm(','float _e27x = fbm(')}.items():
        try: c.edit(x); r[k]='ACCEPTED'
        except ValueError as e: r[k]=str(e)
    assert 'ACCEPTED' not in r.values(),r
    out[l]=dict(input=c.PINS[l],output=hashlib.sha256(t.encode()).hexdigest(),added=sum(x[0]=='+' for x in d)-1,removed=sum(x[0]=='-' for x in d)-1,rejects=r)
(P/'pins.json').write_text(json.dumps(out,indent=1)); print(json.dumps(out,indent=1))
