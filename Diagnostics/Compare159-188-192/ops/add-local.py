from pathlib import Path
def patch(f,a,b):
 p=Path(f)
 t=p.read_text()
 assert t.count(a)==1,a[:100];p.write_text(t.replace(a,b))
patch('gallery.py',"""a['proof']={}""","""a['zones']={}
for f in ('crops','matched-crops','aligned-crops-159'):
 for r in rows(f):
  def arm(n):return keys.index(r[n]) if r[n] in keys else 6
  pair='-'.join(str(x) for x in sorted([arm('left'),arm('right')]))
  rr=a['zones'].setdefault(r['id'],{}).setdefault(pair,{})
  assert r['zone'] not in rr
  rr[r['zone']]=[float(r['mae']),int(r['gt8']),int(r['peak'])]
assert len(a['zones'])==56 and all(len(arms)==13 and all(len(z)==3 for z in arms.values()) for arms in a['zones'].values())
a['proof']={}""")
patch('gallery.html','<a id="probeLink" hidden></a><canvas id="lens" width="1250" height="620"></canvas>', '''<a id="probeLink" hidden></a><canvas id="lens" width="1250" height="620"></canvas>
<details id="regional" open><summary>近中远取样框内，多少像素变化超过 8 级</summary>
<div class="table" id="roiStats"></div>
<p class="hint">点击百分比可直接放大这两张图。每框 115,092 个像素，按 RGB 最大通道差计数。三列固定用上方预设的区域，自选位置不改变表格。百分比仅反映变化覆盖率。</p></details>''')
patch('gallery.html','setZone(state.zone);pair();perf(state.subset);passData();timing();','setZone(state.zone);pair();perf(state.subset);passData();timing();localStats();')
patch('gallery.html','function setZone(z,x,y){',"""function localStats(){
  const panels=data.zones[pad(state.n)];
  const ns=data.roi[cl(state.n-1)];
  const items=[['188 两档',0,3],['159 两档 · 按旧版尺寸',1,4],['192 两档',2,5],['159 等尺寸 / 159 均衡',6,4],['159 等尺寸 / 188 原生',6,0],['159 均衡 / 188 均衡',4,3],['188 原生 / 192 原生',0,2],['188 均衡 / 192 均衡',3,5]];
  table('roiStats',['图 '+pad(state.n),...ns.map(z=>z[0]+'景')],items.map(([label,l,r])=>{
   const id=[l,r].sort((a,b)=>a-b).join('-');
   return [label,...ns.map(([z],j)=>{
    const [mae,n,peak]=panels[id][z];
    const d=n===0?'0%':(n<12?'&lt;0.01%':(n*100/115092).toFixed(2)+'%');
    return '<button data-pos="'+j+'" data-l="'+l+'" data-r="'+r+'" style="min-height:29px;line-height:1.3;font-size:13px;padding:4px 9px" title="超过 8 级 '+n.toLocaleString()+' 个像素，峰差 '+peak+'，通道平均绝对差 '+mae.toFixed(4)+'">'+d+'</button>'
   })]
  }));
  for (let button of $('roiStats').querySelectorAll('button')){
    button.onclick=()=>{
     $('one').value=button.dataset.l;$('two').value=button.dataset.r;
     setZone(Number(button.dataset.pos));pair();
     if($('wipe').dataset.zoom!=='1')$('zoom').click();
     $('diff').scrollIntoView({block:'start',behavior:'smooth'});
    }
  }
}
function setZone(z,x,y){""")
patch('check-more.cjs',"assert(await p.locator('#verification').isHidden())","""assert(await p.locator('#verification').isHidden())
 assert.equal(await p.locator('#roiStats button').count(),24)
 await p.locator('#roiStats button').nth(13).click()
 assert.equal(await p.locator('#one').inputValue(),'6')
 assert.equal(await p.locator('#two').inputValue(),'0')
 assert(await p.evaluate(()=>state.zone===1&&state.n===7))
 assert((await p.locator('#roiStats button').nth(13).getAttribute('title')).includes('54,904')||(await p.locator('#roiStats button').nth(13).getAttribute('title')).includes('54904'))""")
patch('draft.py','[逐机位查看 56 组六图](index.html#scenes)','[逐机位查看 56 组六图](index.html#scenes) · [07 近中远差异表](index.html?id=07#regional)')
patch('draft.py','**159 均衡的 39 号异常只在首轮出现。**','''**不拼接缺帧的交叉检查。** 只取所有原生运行都记录完整、光照相同的 38 段，统一排除 12、13、14、28 及第三时段。188 为 17.80 FPS，159 按原上限为 22.59 FPS，等尺寸为 16.54 与 16.28 FPS。192 首测为 22.28 FPS，异常趟保留下来的同一批航段为 16.56 FPS{common_retest()}。这样仍有明显波动。该子集是事后排障用，单独列出，不替代完整正式成绩。[共同航段](data/sensitivity.csv) · [所有原生批次 GPU 间隔](data/native-gaps.csv)

**159 均衡的 39 号异常只在首轮出现。**''')
patch('draft.py','def pulse_result():',"""def common_retest():
 data=[r for r in files('sensitivity') if r['run']=='closing2' and r['subset']=='same-sun']
 if finish:assert len(data)==1
 return ('，重飞 '+number(data[0]['fps'])+' FPS') if data else ''
def pulse_result():""")
patch('analyze-final.sh','"$PY" paired.py','"$PY" paired.py\n"$PY" sensitivity.py')
