from pathlib import Path
import hashlib,csv,json,zipfile,shutil,os
f=Path(os.environ['F'])
root=f/'airframe-216-20261219-123601-e0ef91/data'
out=Path(os.environ['V'])/'Deliveries/Arc49-Duo216'
assert not out.exists()
shots=list(csv.DictReader((root/'flight.csv').open()))
assert len(shots)==8 and all(r['fx']==r['rt']==r['quality']=='1' and int(r['status'])==4 and int(r['interrupted'])==0 for r in shots)
assert (root/'warmup/01.png').read_bytes()==(root/'01.png').read_bytes()
out.mkdir()
lines=['# Arc 49 · iPhone Duo 实拍','', '0.10.29 Build 216，均衡画质，硬件光追，原空间超分 1536×1081 → 2853×2007。按拍摄序号归档，当前版本的默认测试机为 Arc 07。','','|图号|时段与机位|','|---|---|']
for i,(r,label) in enumerate(zip(shots,['白天 · 机头','白天 · 机背','白天 · 腹面与闭合舱门','白天 · 跑道','白天 · 驾驶舱','黄昏 · 跑道','落日 · 飞行','夜间 · 喷口']),1):
 n=f'{i:02}'
 assert n==r['id'] and r['scene'].startswith('Arc49')
 shutil.copyfile(root/(n+'.png'),out/(n+'.png'))
 lines.append(f'|[{n}]({n}.png)|{label}|')
shutil.copyfile(root/'flight.csv',out/'flight.csv')
lines+=['','首次拍摄的 01 与重画逐字节一致。三人看图记录了舱盖透光、夜景暗部、左侧导航屏下沿的轻微遮挡。静帧未验证运动闪烁与座舱点按。']
(out/'README.md').write_text('\n'.join(lines)+'\n')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
(out/'SHA256SUMS').write_text(''.join(f'{sha(p)}  {p.name}\n' for p in sorted(out.iterdir())))
fs=sorted(out.iterdir())
z=out/'Arc49-Duo216.zip'
with zipfile.ZipFile(z,'x') as h:
 for p in fs:h.write(p,p.name)
with zipfile.ZipFile(z) as h:
 assert h.testzip() is None and [p.name for p in fs]==h.namelist()
 for p in fs:assert p.read_bytes()==h.read(p.name)
print(z,sha(z))
