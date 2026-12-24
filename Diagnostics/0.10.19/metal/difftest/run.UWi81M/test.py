from pathlib import Path
import csv,hashlib,numpy as np,os,subprocess,sys
root=Path(__file__).resolve().parent/'input'
script=Path('bench/render019/diff.py').resolve()
print(root, hashlib.sha256(script.read_bytes()).hexdigest())
f='03-0000.bgra'
g='03-0001.bgra'
h='27-0000.bgra'
a=np.zeros((1081,1536,4),np.uint8)
a[0,0]=[20,10,25,5]
a[5,101]=[255,50,10,1]
z=a.copy()
z[0,0]=[32,1,25,10]
z[5,101,1]=100
b=a.copy()
b[0,0]=[21,2,25,10]  # within, max delta 8
b[5,101]=[0,100,10,1] # max delta 255, outside 255
b[-1,-1,3]=9 # alpha-only, outside 9
b[101,87,0]=8 # not counted for strict >8
c=a.copy()
c[0,0]=[34,0,24,11] # outside 2 rather than 14
for arm,images in [('Z',{f:z,g:a,h:a}),('C',{f:c,h:z}),('B',{f:b,g:a}),('A',{f:a,g:a,h:a})]:
    d=root/arm
    d.mkdir(parents=True)
    for path,img in images.items():
        img.tofile(d/path)
def run(check=None):
    p=subprocess.run([sys.executable,script,root],capture_output=True,text=True)
    print((p.stderr or p.stdout).strip().splitlines()[-1])
    if check:
        assert p.returncode and check in p.stderr
    else: assert p.returncode == 0
run()
target=root/'diff.csv'
data=target.read_bytes()
rows=list(csv.DictReader(target.open()))
assert [(r['arm'],r['file']) for r in rows]==[('B',f),('C',f),('Z',f),('B',g),('Z',g),('C',h),('Z',h)]
def metrics(i):
    r=rows[i]
    return tuple(int(r[k]) for k in 'changed peak gt8 outside outside_peak outside_gt8 rgb_changed alpha_changed'.split())
assert metrics(0)==(4,255,2,3,255,2,3,2)
assert rows[0]['box']=='0,0,1535,1080' and rows[0]['outside_box']=='87,5,1535,1080'
assert metrics(1)==(1,14,1,1,2,0,1,1)
assert metrics(2)==(2,50,2,0,0,0,2,1)
assert metrics(3)==(0,)*8 and rows[3]['box']==''
assert metrics(5)==(2,50,2,2,50,2,2,1)
for i,(name,reason,src) in enumerate([('no-A','baseline','A'),('no-Z','baseline','Z'),('no-frame','Missing','Z/'+h),('short','expected','B/'+g),('duplicate','Duplicate','C/'+h),('link','Reused input','C/'+h)]):
    orig=root/src
    if i<4:
        moved=root/name
        orig.rename(moved)
        if i==3: orig.write_bytes(b'abc')
        run(reason)
        moved.replace(orig)
    else:
        alias=root/'C'/('27-00000.bgra' if i==4 else g)
        if i==4: alias.write_bytes(orig.read_bytes())
        else: os.link(orig,alias)
        run(reason)
        alias.rename(root/name)
    assert target.read_bytes()==data
run()
assert target.read_bytes()==data
print('all passed')
