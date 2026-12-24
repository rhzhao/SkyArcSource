from pathlib import Path
p=Path('site.js')
s=p.read_text().replace('−5.4% 至 −7.2%</b><small>首轮日昏 × 两档 · 首秒后 FPS','4 组均慢</b><small>日昏两档 · 首秒后 FPS 下降 5.4%–7.2%').replace('新差点','新增差异像素').replace('出现新增差异像素','出现画面差异').replace('放大后截至 255','放大上限 255').replace('f.value=xs.findIndex(x=>x[1]===Math.max(...xs.map(a=>a[1])))','const high=Math.max(...xs.map(a=>a[1])); f.value=xs.findIndex(x=>x[1]===high)').replace('频率。\\\')}', '频率。\\\')}').replace("频率。')}</div>","频率。')}")
s=s.replace('function extraTeam(g){',"""function extraTeam(g){
 if(g==='05')return `<section class="panel gap"><h2>零个获胜样本，为什么还会变图？</h2>
 <p>VO 每趟旁路检查了 690 帧、4,947,864 个分段。302,665 个提议省掉的分段没有观测到获胜样本。在港铁的 30 帧里，可以考虑省去的三角形占 10.16%。这个比例不能当成节省的帧时。</p>
 <div class="gap cols">${pic(15)}${pic(16)}</div>
 ${grid(['实裁 V','变动像素','最大通道差','峰值坐标'],[['白天 07','470','68','2443, 1341'],['黄昏 21','356','74','2443, 1341']])}
 <p>这两张的变化位置有 284 个重合。两时段 28 张里有 7 张变化，合计 2,677 个差点，其中 100 个峰差大于 8。原先已知的两簇港铁差异没有重现。旁路保持绘制范围，实裁会改变绘制起点和范围，需分别排查图元起点、等深顺序与邻近像素导数。</p>
 <div class="tools gap">${jump('image/15','定位最大差异')}${doc(P.D+'reviews/measure/edge-stop-221.md','原始停止记录')}</div></section>`;
 if(g==='02')return `<section class="panel gap"><h2>命中一致，颜色却变了</h2>
 <p>日昏各核过东岸 30 个连续姿态，每个时段都有 4,700,843 个有效胜者。类别、编号、材质、距离四项都没有新增差异。以第 565 个姿态为例，两个时段的计数相同。</p>
 ${grid(['总发射点','未命中','城市胜出','地形胜出'],[['165,891','1,820','70,666','93,405']])}
 <div class="gap cols">${pic(17)}${pic(18)}</div>
 <p>比对伴随颜色图，白天有 1,488 个像素超出原版五拍范围，黄昏有 531 个。诊断版本与颜色版本相互独立，内部网格和显示像素也没有逐一绑定。仅凭这些计数无法把每处变色归给玻璃或求交顺序。完整 34 姿态还因越顶机位流送输入不一致，各时段只有 33 个可比。</p>
 <div class="tools gap">${doc(P.D+'reviews/measure/east-221.md','东岸命中明细')}${doc(P.D+'reviews/measure/glass-stop-221.md','原始停止记录')}</div></section>`;""")
s=s.replace('<section class="panel gap"><h2>真实航程与固定姿态要分开读</h2>',"""<section class="panel gap"><h2>一个像素，能跳过哪些判断？</h2>
 <p>试着切换材质号。FS 只是把原公式移入函数，F 在两组细分条件外各加一道判断。下图按实际 221 代码简化，选用整数示例，早返回后不再执行下游判断。</p>
 <div class="tabs gap" id="swatches">${[0,35,48,51,64].map((n,i)=>`<button data-mat="${n}" aria-pressed="${i===0}">材质 ${n}</button>`).join('')}</div>
 <div id="drill" aria-live="polite"></div>
 <small>颜色标出当前经过的步骤。这里演示源码控制流，不能由框数推算 GPU 实际执行的指令数。</small></section>
 <section class="panel gap"><h2>真实航程与固定姿态要分开读</h2>""")
s=s.replace("function init(){","""function init(){
 if($('swatches')){
 const examples={0:['跳过原值组','跳过取整组','街道铺装'],35:['跳过原值组','进入取整组','原值 35 分支'],48:['进入并继续','进入取整组','街道铺装'],51:['进入原值组','无须再判','原值 51 返回'],64:['跳过原值组','进入取整组','取整 64 分支']};
 let bs=[...$('swatches').querySelectorAll('button')];
 for(const b of bs)b.onclick=()=>{let n=+b.dataset.mat;bs.forEach(x=>x.setAttribute('aria-pressed',x===b));$('drill').innerHTML=flow([`输入 · ${n}`,...examples[n].map((x,i)=>`<span class="${/跳过|无须/.test(x)?'small':'good'}">${['47–53','取整 ≥ 32','输出路径'][i]}<br>${x}</span>`)])};bs[0].click()
 }""")
p.write_text(s)
q=Path('style.css')
q.write_text(q.read_text().replace('.blend img{position:absolute;', '.blend img{position:absolute;inset:0;object-fit:fill;')+'\\n@media(max-height:825px){.deck>aside{position:static}}\\n'.replace('\\n','\n'))

