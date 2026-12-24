import base64,hashlib,json,csv,os,pathlib,io
from PIL import Image
D=pathlib.Path(os.environ['D']);R=pathlib.Path(os.environ['R'])
series=list(csv.DictReader((R/'still.csv').open()))
images={}; idx=['# Build 210 · 同尺寸无损原图','','E 省电，R 均衡关光追，B 均衡开光追。M 是 R 关闭海面平面倒影，P 是 B 关闭海面平面倒影。每组内顺序固定。','','| 机位 | E | R | B | M | P |','|---|---|---|---|---|---|']
notes=['贴海飞行，注意山脊、桥梁倒影和机尾白浪。','看坡上建筑和树影。','城区拉升，留意路面明暗与山脊。','湖岸滚转，比较水面和前景投影。','看北城水岸的反光与建筑立面。','比较下方草坡树影，再看右侧河湾。','比较玻璃、道路和码头。','比较近岸树影和远桥倒影。','此处两档均衡和省电都没有海面倒影绘制。','切换 B 与 P，湖面局部反射仍在，海面倒影对这里的输出没有贡献。','B 已按高度停止海面倒影绘制，R 仍会绘制。','远景海面，R 与 B 的倒影衰减高度不同。','看远处红桥和近岸投影。','看凝结云、机翼和机身高光，三档都保留了凝结效果。']
overrides={15:'比较水面暖色亮带如何被桥和山遮挡。',20:'比较机腹下方和左侧树的长影。切换 B 与 P，右岸水面仍会发生变化。',22:'左下近岸有一条硬边。均衡在水深 24 米处突然切断树影，单关平面倒影无法消除。',23:'此机位省电的 GPU 时间与均衡接近。高空树影不贡献像素，山脊遮挡仍影响机身。',24:'比较 B 与 P，整张图相同。再切到 E，岛岸、水面与树影会变，说明局部反射仍有价值。'}
hashes=[]
for i,row in enumerate(series,1):
 n=f'{i:02}';assert n==row['id']
 images[n]={};parts=[]
 row['note']=overrides.get(i,notes[(i-1)%14])
 for a in 'ERBMP':
  raw=(D/f'thumbs/{a}/{n}.jpg').read_bytes();images[n][a]='data:image/jpeg;base64,'+base64.b64encode(raw).decode()
  assert Image.open(io.BytesIO(raw)).size==(1000,703)
  path=f'images/{a}/{n}.png'
  im=Image.open(R/path)
  assert im.size==(1536,1081)
  assert im.tobytes()==Image.frombytes('RGBA',im.size,(D/f'photo/{a}/{n}-0001.bgra').read_bytes(),'raw','BGRA').convert('RGB').tobytes()
  hashes.append(f'{hashlib.sha256((R/path).read_bytes()).hexdigest()}  {path}')
  parts.append(f'[{n} · {a}]({path})')
 idx.append('| '+n+' '+('白天' if i<=14 else '黄昏')+' · '+row['name']+' | '+' | '.join(parts)+' |')
(R/'Photos.md').write_text('\n'.join(idx)+'\n');(R/'Photos.sha256').write_text('\n'.join(hashes)+'\n')
page=(D/'view.html').read_text().replace('DATA_SERIES',json.dumps(series,ensure_ascii=False)).replace('IMAGE_BYTES',json.dumps(images))
(R/'Compare.html').write_text(page)
(D/'gallery.js').write_text(page.split('<script>')[1].split('</script>')[0])
print(len(hashes),len(page))
