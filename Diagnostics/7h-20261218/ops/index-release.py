"""One index of the 56 release captures. Preserve the host's original numbering."""
from pathlib import Path
import os,hashlib,csv,json
from collections import defaultdict
from datetime import datetime
root=Path(os.environ['H'])
source=root/'release'
base=Path(os.environ['B']).resolve()
delivery=Path(os.environ['SSD'])/'Deliveries/0.10.20'
shots=Path((source/'photos.ok').read_text())/'data'
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):
 with p.open() as f:return list(csv.DictReader(f))
r=read(shots/'flight.csv')
assert len(r)==56
def filelink(p):
 assert p.is_absolute() and p.is_file()
 return '<'+str(p)+'>'
names='白天 黄昏 暮光 夜间'.split()
intro='''# SkyArc 0.10.20 · Build 192 真机原图

iPhone Duo，均衡飞行，原天气，硬件光追。内部 1536×1081，MetalFX 输出 2853×2007。每行对应同一次拍摄内的原始 PNG、回放时间与相机高度。画面不叠加操纵界面。阶段测量与截图分开进行。

'''
def table(rows):
 text='|编号与原图|时段|机位|回放秒|高度 m|\n|---|---|---|---:|---:|\n'
 for i,row in enumerate(rows,1):
  k=row['id']
  assert k==f'{i:02}' and row['period']==str((i-1)//14)
  p=shots/(k+'.png')
  assert p.is_file()
  text+=f"|[{k}]({filelink(p)})|{names[(i-1)//14]}|{row['scene']}|{float(row['t']):.2f}|{float(row['y']):.1f}|\n"
 return text
ui=Path(os.environ['Y'])/'hud8'
text=intro+table(r)+'\n## 飞行界面参考\n\n模拟器画面与自动航段分开编号。L 为 158 的 Duo 外屏，S 为新版外屏。H 为界面离屏测试。\n\n'
for code,folder in [('L',root/'ui/cover'),('S',root/'ui/current6'),('H',ui)]:
 nums=list(range(1,18)) if code=='H' else [1,3,5] if code=='L' else [1,3,8,34]
 paths=[]
 for n in nums:
  k=f'{code}{n:02}'
  paths.append(f'[{k}]({filelink(folder/(k+".png"))})')
 text+='　'.join(paths)+'\n\n'
tw=[]
for n in range(1,8):
 k=f'TW{n:02}'
 a=[]
 for label,dirn in [('Dev','devTW5'),('Mac','macTW5')]:
  p=Path(os.environ['Y'])/dirn
  candidates=[f for f in p.rglob(k+'.png')]
  if len(candidates)==1:a.append(f'[{label} {k}]({filelink(candidates[0])})')
 if a:tw.append('　'.join(a))
if len(tw)==7:text+='## 暮光方向校验\n\n'+'\n\n'.join(tw)+'\n'
with (delivery/'Images.md').open('x') as out:out.write(text)
print('Index',len(r),'TW',len(tw))
