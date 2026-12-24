from measure import *
from PIL import Image
import base64,io
stages={(r['id'],r['arm']):r for r in rows(R/'before-fx.csv')}
flight={(r['id'],r['arm']):r for r in rows(R/'routes.csv')} if (R/'routes.csv').exists() else {}
series=[];images={}
info=['比较桥、山在海面留下的倒影。省电仍保留近处的浪纹、白浪和高光。','看坡上建筑与岸边影子，倒影在这里占用较长时间。','看街道的投影和机背涂装。','看湖岸和滚转时的机翼。航线将湖畔滚转标作城区。','留意北城沿岸的反光和建筑。','看下方草坪的树影、房屋投影和右侧河湾。','看玻璃上的太阳高光、天空颜色和周围楼宇的倒影。','比较右下近树、左下的水色和左上桥墩的倒影。','这里三档均未绘制海面平面倒影。','这里看得到山湖。均衡仍绘制了海面的平面倒影。Mac 单独关闭这一项后，湖面的局部反光仍在。','在这个高度，均衡关光追仍画平面倒影，开光追反而已停画。','观察远处的海岸明暗和城市轮廓。','近岸影子和远处楼群都在视野中。','对照机翼周围凝结云和机后雾带，三档都保留这项效果。']
ov={28:'观察机翼周围的凝结和机后雾带。均衡关光追的定点 GPU 耗时在八帧内从 21.64 升到 27.25 ms，不能用它推算昼昏差异。',15:'夕阳下看远山和桥对海面高光的遮挡。',20:'对比下方草坡树木的长影和右侧河湾反光。均衡关光追仍有树影。',21:'观察右侧玻璃金色高光和码头水中的楼影。',22:'将滑条拖到约三分之一，留意左下水面的折线。切回 08 白天，检查同一位置。',24:'山湖在画面内。均衡仍在绘制海面倒影。Mac 单项对照中，关海面倒影不影响这个湖的局部反射。',25:'不含超分的场景耗时，均衡开光追略低于省电。关光追时还在绘制平面倒影。'}
for i in range(1,29):
 n=f'{i:02}';images[n]={}
 record=dict(id=n,name=cams[n,'E']['scene'],note=ov.get(i,info[(i-1)%14]))
 for a in 'ERB':
  raw=(D/f'embed/{a}/{n}.jpg').read_bytes();images[n][a]='data:image/jpeg;base64,'+base64.b64encode(raw).decode()
  with Image.open(io.BytesIO(raw)) as im:
   assert im.size==(1000,703); im.verify()
  stat=stages[n,a];f=flight.get((n,a))
  record[a]={'gpu':float(stat['med_before_fx']),'fps':float(f['fps']) if f else None,'low':int(f['worst_1s']) if f else None}
 series.append(record)
s=(D.parent/'view.html').read_text().replace('M5 Pro 离屏','iPhone Duo 真机').replace('省电对照 210','iPhone Duo · 省电对照 210')
s=s.replace(',M:"R 关平面倒影",P:"B 关平面倒影"','')
s=s.replace('上方为定点 GPU 毫秒数，越小越好。这里比较同尺寸场景，计时不含截屏、界面、超分或上屏。预览已嵌入网页，像素统计取自 1536 × 1081 原图。','帧率取整段实际显示间隔。最慢一秒为完整滑窗内的帧数。GPU 毫秒数取固定机位、超分前场景耗时。各档每时段实飞一趟，受热态和顺序影响。')
s=s.replace('拖动画面或滑条切换。左侧选省电，右侧选均衡关光追，可看省电额外取舍。比较 B 与 P 或 R 与 M，可单独看关掉海面平面倒影的后果。后两项为实验开关。','三档同为 1536 × 1081 输入。E 取放大前的场景，R 与 B 取 MetalFX 后的 2853 × 2007 场景。网页内嵌同宽预览。切换 01–14 和 15–28，比较相同机位下的白天与黄昏。')
s=s.replace('display:flex;gap:10px;flex-wrap:wrap}#costs span','display:grid;grid-template-columns:repeat(3,1fr);gap:6px}#costs span').replace('#costs b{color:#7ce8d0}', '#costs b{color:#7ce8d0;font-size:1.2em}#costs small{display:block;color:#b4c5d3}#costs i{display:block;font:inherit;color:#e8eff8}')
s=s.replace("k+'　<b>'+Number(d[k]).toFixed(2)+'</b> ms", "k+' · '+labels[k]+'<i><b>'+(d[k].fps===null?'—':d[k].fps.toFixed(1))+'</b> FPS</i><small>最慢 1 秒 '+(d[k].low??'—')+' 帧</small><small>GPU '+d[k].gpu.toFixed(2)+' ms</small>")
s=s.replace('max-height:70vh;', 'max-width:1000px;').replace('DATA_SERIES',json.dumps(series,ensure_ascii=False)).replace('IMAGE_BYTES',json.dumps(images))
assert 'd[k].gpu' in s
(R/'Compare.html' if flight else D/'review.html').write_text(s)
(D/'test-gallery.js').write_text((D.parent/'test-gallery.js').read_text().replace('/thumbs/', '/embed/').replace('ERBMP','ERB').replace('140 embedded','84 embedded').replace("assert.ok(UI.name.textContent.startsWith(n))","assert.ok(UI.name.textContent.startsWith(n));assert.ok(UI.costs.innerHTML.includes('FPS') && !UI.costs.innerHTML.includes('NaN'))"))
print('Preview images:',len(series)*3,'Legs:',len(flight),'Size:',len(s))
