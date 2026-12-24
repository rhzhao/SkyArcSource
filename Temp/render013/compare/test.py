import csv
from pathlib import Path
import subprocess
import tempfile
from PIL import Image

tool = '/Volumes/SkyArcStorage/Workspace/SkyArcEngine/bench/render013/compare.py'
root=Path(tempfile.mkdtemp(dir='.'))
a,b,out = root/'a',root/'b',root/'out.csv'
a.mkdir()
b.mkdir()
def check(label, fail='', dst=out):
    prev=dst.read_bytes() if dst.exists() else None
    run=subprocess.run(['python3','-B',tool,a,b,dst],capture_output=True,text=True)
    if fail:
        assert run.returncode==2 and fail in run.stderr, run.stderr
        assert (dst.read_bytes() if dst.exists() else None)==prev
    else:
        assert run.returncode==0,run.stderr
    print('OK',label)
    if not fail:
        with out.open() as f: return list(csv.DictReader(f))

check('empty','no PNG')
x,y = '42-7550.png', '14-7800.png'
p=Image.new('RGBA',(5,4),(255,0,0,255))
q=Image.new('RGBA',(5,4),(255,0,0,0))
q.save(b/x)
p.save(a/x)
p.save(a/y)
check('missing',y)
q.putpixel((1,2),(0,8,1,0))
q.putpixel((4,1),(255,0,8,0))
q.putpixel((2,2),(255,9,0,0))
q.save(b/y)
r,s=check('PNG pair')
assert [r['file'],s['file']]==[y,x]
assert [int(r[k]) for k in ('pixels','changed','max','gt8','x_min','y_min','x_max','y_max')]==[20,3,255,2,1,1,4,2]
assert float(r['mae'])==(255+8+1+8+9)/60
assert int(s['changed'])==0 and not any(s[k] for k in ('x_min','y_min','x_max','y_max'))
print(out.read_text())
(root/'png.csv').write_bytes(out.read_bytes())
p.save(b/'15.png')
check('extra','15.png')
(b/'15.png').rename(root/'15.png')
q.resize((4,5)).save(b/x)
check('resolution','expected 5x4')
(b/x).rename(root/'broken-dim.png')
q.save(b/x)
for folder in [a,b]:
    (folder/'profile.csv').write_text('id,ms\n14,7800\n42,7550\n')
check('profile')
check('protect source profile','separate',b/'profile.csv')
for folder in [a,b]:
    (folder/x).rename(root/(folder.name+x))
check('mutual missing detected by manifest','42-7550')
for folder in [a,b]:
    (folder/y).rename(root/(folder.name+y))
    (folder/'profile.csv').write_text('id,ms\n14,7800\n')
buf=bytearray(1536*1081*4)
(a/'14-7800.bgra').write_bytes(buf)
buf[-4:]=bytes([1,8,9,255])
(b/'14-7800.bgra').write_bytes(buf)
row,=check('BGRA')
assert int(row['max'])==9 and int(row['gt8'])==1 and int(row['x_min'])==1535 and int(row['y_max'])==1080 and float(row['mae'])==18/(1536*1081*3)
print(out.read_text())
(b/'14-7800.bgra').write_bytes(buf[:-1])
check('truncated BGRA','expected 1536x1081')
(b/'14-7800.bgra').write_bytes(buf)
print(root)
