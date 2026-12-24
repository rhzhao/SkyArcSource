const pic=d.gallery,sel=$('number'),bar=$('reveal'),px=$('px'),sides=['L','R'];
let currentPair=2,ticket=0,photoMode='wipe',factor=8,fullImage=false,pending=false,page=0,filter='all',zoomNative=false;
const pad=n=>String(n).padStart(3,'0'),filename=(a,s)=>a.id+'-'+s+'.png',photoUrl=(a,s)=>imgDir+filename(a,s),thumb=(a,s)=>d.photos[a['uid'+s]],who=(a,s)=>a[s==='L'?'left':'right'],cropName=(a,i)=>{let [x,y]=a.points[i];return [Math.max(0,Math.min(a.width-65,x-32)),Math.max(0,Math.min(a.height-51,y-25))]},canFile=/^(file|https?):$/.test(location.protocol)&&!new URLSearchParams(location.search).has('embedded','1');
const clipAt=(a,s,k)=>d.clips[a['uid'+s]]?.[k],epochText=a=>a.time==null?'':Number(a.time.toFixed(3))+' s',basis=a=>a.platform==='iPhone'?'iPhone · 历史截图':a.platform==='小样'?'Mac · 局部代理':'Mac · 离屏';
const targets=[[1,30,'定点盲审'],[31,90,'HLP 第一段'],[91,150,'F 第二段'],[151,210,'F 第一段'],[211,270,'HLP 第二段'],[271,275,'定位与复画'],[276,290,'228–230 材质'],[291,309,'221 裁剪和玻璃'],[310,317,'223 / 225 对照'],[318,329,'切段与控制'],[330,348,'X2 / X3'],[349,364,'旧 F 对照'],[365,385,'玻璃与复画'],[386,403,'法线与复画']];
const pc=n=>{let digits=n===0?0:n<.001?5:n<.1?4:3;return n.toFixed(digits)+'%'};
const pairLink=(i,desc)=>'<button type="button" data-showpair="'+pad(i)+'">'+pad(i)+(desc?' · '+text(desc):'')+'</button>';
function choosePressed(container,key,value){$(container).querySelectorAll('[data-'+key+']').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset[key]===value)))}
sel.innerHTML=pic.map((a,i)=>'<option value="'+i+'">'+a.id+'　'+text(a.source)+' · '+a.serial+'　'+(a.count?int(a.count)+' 点':'同图')+'</option>').join('');
let urlStamp=0,urlLater=0;
function reversedPair(a){return a.first!==a.id&&pic[Number(a.first)-1].uidL!==a.uidL}
function syncUrl(a){
 clearTimeout(urlLater);
 if($('blind').hidden||location.hash==='#pair-'+a.id)return;
 const set=()=>{if($('blind').hidden||pic[currentPair]!==a)return;urlStamp=performance.now();try{history.replaceState(null,'','#pair-'+a.id)}catch{}};
 const delay=400-(performance.now()-urlStamp);
 if(urlStamp&&delay>0)urlLater=setTimeout(set,delay);else set()
}
function modeUpdate(){
 let a=pic[currentPair],both=photoMode==='both',wipe=photoMode==='wipe',st=$('stage');
 st.dataset.mode=photoMode;st.dataset.proxy=String(a.width===128);
 st.style.aspectRatio=(a.width*(both?2:1))+'/'+a.height;
 $('iL').hidden=photoMode==='right';$('iR').hidden=photoMode==='left';
 $('iR').style.clipPath=wipe?'inset(0 0 0 '+bar.value+'%)':'none';
 $('cur').style.left=bar.value+'%';$('cur').hidden=!wipe||bar.value==0||bar.value==100;$('wipe').hidden=!wipe;
 choosePressed('showMode','mode',photoMode);showMarks();statusImage();resizeStage()
}
function moveBar(ev){const b=$('stage').getBoundingClientRect();if(!b.width||photoMode!=='wipe')return;bar.value=Math.min(100,Math.max(0,(ev.clientX-b.left)*100/b.width));$('iR').style.clipPath='inset(0 0 0 '+bar.value+'%)';$('cur').style.left=bar.value+'%';$('cur').hidden=bar.value==0||bar.value==100}
bar.oninput=modeUpdate;
$('stage').onpointerdown=ev=>{if(photoMode!=='wipe'||ev.button!==0)return;$('stage').setPointerCapture(ev.pointerId);moveBar(ev)};
$('stage').onpointermove=ev=>{if($('stage').hasPointerCapture(ev.pointerId))moveBar(ev)};
$('showMode').onclick=ev=>{let b=ev.target.closest('[data-mode]');if(!b)return;photoMode=b.dataset.mode;if(photoMode==='wipe'&&(bar.value==0||bar.value==100))bar.value=50;modeUpdate()};
function showMarks(){
 const a=pic[currentPair],svg=$('dots');let n=+px.value,both=photoMode==='both',m=$('marks').checked;
 if(!a.count||!m){svg.innerHTML='';svg.style.visibility='hidden';return}
 svg.style.visibility='visible';svg.setAttribute('viewBox','0 0 '+(both?2:1)*a.width+' '+a.height);
 const [x,y]=a.points[n],f=a.width*(both?2:1)/Math.max(140,$('stage').clientWidth);
 let attrs=' stroke-width="1.4" vector-effect="non-scaling-stroke" fill="none"';
 let path=a.points.map(([x,y])=>'M'+(x+.5)+' '+(y+.5)+'h.01').join('');
 let marks='<path d="'+path+'" stroke-linecap="round" stroke="#ff7244" '+attrs+'/>';
 marks+='<circle cx="'+(x+.5)+'" cy="'+(y+.5)+'" r="'+(11*f)+'" stroke="#0f2024" stroke-width="3" vector-effect="non-scaling-stroke" fill="none"/><circle cx="'+(x+.5)+'" cy="'+(y+.5)+'" r="'+(11*f)+'" stroke="#ffe34c"'+attrs+'/>';
 svg.innerHTML=marks+(both?'<g transform="translate('+a.width+' 0)">'+marks+'</g>':'')
}
$('marks').onchange=showMarks;
function assignImg(im,src){if(im.getAttribute('src')!==src)im.src=src}
function pointPhoto(a,n,side,v,col,crop){
 let id=side.toLowerCase(),im=$('z'+side),parent=im.parentElement,frame=parent.querySelector('i');
 let tile=clipAt(a,side,crop.join('_')),sample=!fullImage&&!tile;
 let rgb=col.slice(side==='L'?0:3,side==='L'?3:6),color='rgb('+rgb.join(',')+')';
 $(id+'value').innerHTML='<span style="background:'+color+'"></span>'+rgb.join(' · ');
 $(id+'cap').textContent=a.id+'-'+side+'　'+who(a,side);
 im.alt=filename(a,side)+' · 坐标 ('+v[0]+', '+v[1]+')';
 frame.hidden=!$('outline').checked||sample;parent.style.background=sample?color:'';im.hidden=sample;
 if(sample){im.removeAttribute('src');return false}
 assignImg(im,fullImage?photoUrl(a,side):tile);
 const w=fullImage?a.width:65,h=fullImage?a.height:51,x0=fullImage?0:crop[0],y0=fullImage?0:crop[1];
 const x=v[0]-x0,y=v[1]-y0,cx=Math.floor(parent.clientWidth*.5-factor*.5),cy=Math.floor(parent.clientHeight*.5-factor*.5);
 im.style.width=w*factor+'px';im.style.height=h*factor+'px';im.style.left=(cx-x*factor)+'px';im.style.top=(cy-y*factor)+'px';
 frame.style.left=(cx-2)+'px';frame.style.top=(cy-2)+'px';frame.style.transform='none';frame.style.width=(factor+2)+'px';frame.style.height=(factor+2)+'px';return true
}
function focusPixel(){
 const a=pic[currentPair],n=Number(px.value),v=a.points[n];showMarks();if(!v)return;
 const col=a.rgb[n],crop=cropName(a,n),ok=sides.map(s=>pointPhoto(a,n,s,v,col,crop)).every(Boolean);
 $('xy').textContent='('+v[0]+', '+v[1]+')';
 $('pi').textContent=(n+1)+' / '+a.points.length;
 $('less').disabled=n===0;$('more').disabled=n===a.points.length-1;
 $('strongest').setAttribute('aria-pressed',String(n===a.peakIndex));
 $('busiest').setAttribute('aria-pressed',String(n===a.denseIndex&&n!==a.peakIndex));$('busiest').disabled=a.denseIndex===a.peakIndex;
 $('outline').disabled=!ok;
 $('diffLabel').textContent='ΔRGBA　'+(a.test==='L'?'L − R':'R − L')+'　'+v.slice(2).map(t=>t>0?'+'+t:t).join('　');
 $('zoomNote').textContent=(ok?(fullImage?'原图':'内嵌无损选区')+' · 中心为所选像素。'+(fullImage?'':'灰边为选区外。'):'此点仅显示两侧像素的真实色块。选择“最强差点”或“最密区域”可看原图局部。')+(a.dense?' 标记与滑杆取 '+int(a.points.length)+' 个代表点，统计覆盖全图。':'');
 choosePressed('factors','factor',String(factor));$('factors').querySelectorAll('button').forEach(b=>b.disabled=!ok)
}
$('factors').onclick=ev=>{let b=ev.target.closest('[data-factor]');if(!b)return;factor=+b.dataset.factor;focusPixel()};
$('strongest').onclick=()=>{px.value=pic[currentPair].peakIndex;focusPixel()};
$('busiest').onclick=()=>{px.value=pic[currentPair].denseIndex;focusPixel()};
$('outline').onchange=focusPixel;
px.oninput=focusPixel;$('more').onclick=()=>{px.stepUp();focusPixel()};$('less').onclick=()=>{px.stepDown();focusPixel()};
function statusImage(){
 const a=pic[currentPair],dim=a.width+' × '+a.height;
 $('imgstate').textContent=(pending?'正加载两侧原图，先显示内嵌预览。':fullImage?'已加载两侧 PNG 原图 · '+dim+'。':(a.width===128?'已显示 128 × 96 内嵌无损小样。':'当前为内嵌预览。查看 '+dim+' 原图可从工程盘用浏览器打开 index.html。'))+(photoMode==='wipe'?' 拖动画面移动分界线。':'');
 $('lbNative').disabled=!fullImage&&a.width!==128;
 $('lbText').textContent=(fullImage||a.width===128?'原图 '+dim+' · ':'内嵌预览 · ')+(photoMode==='wipe'?'拖动分界线比对。原始像素模式下可拖动滚动条。':'可用上方按钮切换比例，按 Esc 关闭。')
}
function sourceLinks(a){
 const loc=path=>new URL(path.split('/').map(encodeURIComponent).join('/'),base).href;
 $('hashes').innerHTML=sides.map(s=>'<div>'+filename(a,s)+'　'+text(a['sha'+s])+'<br><a target="_blank" rel="noopener" href="'+text(loc(a['raw'+s]))+'">'+text(decodeURI(loc(a['raw'+s]).slice(7)))+'</a></div>').join('<br>');
 const items=[['逐张来源与摘要','evidence/all-photos.csv'],['完整计数','evidence/photo-differences.csv'],['选点 RGB / ΔRGBA','evidence/photo-points.csv']];
 if(a.dense)items.push(['本组全部差点 · NPZ','evidence/probe-'+a.id+'-all.npz']);
 if(a.ref)items.push(['批次记录 · 工程盘',loc(a.ref)]);
 $('pairLinks').innerHTML=links(items);
}
function loadPair(i,reset=true){
 if(i<0||i>=pic.length)return;
 const a=pic[i],stamp=++ticket,old=currentPair;currentPair=i;sel.value=i;fullImage=false;pending=canFile;
 $('prev').disabled=!i;$('next').disabled=i===pic.length-1;
 $('returnPoint').hidden=i<270||i>274;
 $('marks').disabled=!a.count;$('zoomWrap').hidden=!a.count;$('sameState').hidden=!!a.count;
 px.max=Math.max(0,a.points.length-1);if(reset||old!==i){bar.value=50;px.value=a.peakIndex}else if(Number(px.value)>=a.points.length)px.value=0;
 $('viewName').textContent=a.id+' / 403　·　'+basis(a)+'　·　'+a.period+'　·　'+a.caption;
 $('pairTitle').textContent=a.source+'　'+(a.place||a.family);
 for(const s of sides){
  const ln=$('o'+s.toLowerCase()),img=$('i'+s),fn=filename(a,s);
  ln.href=photoUrl(a,s);ln.innerHTML='<b>'+a.id+'-'+s+'　'+text(who(a,s))+'</b> <span>PNG ↗</span>';ln.title=fn+' · 打开原尺寸文件';
  img.alt=fn+' · '+who(a,s);assignImg(img,thumb(a,s));
 }
 const fields=[['变化像素',int(a.count)],['占整幅',pc(100*a.count/a.width/a.height)],['峰值 / 255',a.peak]];
 $('facts').innerHTML=fields.map(([l,z])=>'<div><span>'+l+'</span><b>'+z+'</b></div>').join('');
 $('sameInfo').textContent='已经逐个比较 '+int(a.width*a.height)+' 个像素的四个通道。这个机位相同，仍需分别判断其他机位、时序与性能。';
 $('previewMeta').innerHTML=(a.count?[['只差 1 级',a.single],['≥ 8 级',a.at8],['≥ 32 级',a.at32],['≥ 64 级',a.at64],['最密 32 × 32',a.denseCount]]:[['全图同色',a.width*a.height]]).map(([k,v])=>'<span>'+k+'　<b>'+int(v)+'</b> 点</span>').join('');
 $('typeBadge').className='badge'+(a.count?' flag':'');$('typeBadge').textContent=a.kind;
 $('metatitle').textContent=[a.period,a.platform==='iPhone'&&a.caption.startsWith('固定')?a.caption:'记录 '+a.serial,a.time==null?'代理场景':'机位 '+epochText(a),a.first!==a.id?'同图对首见 '+a.first+(reversedPair(a)?'（左右反序）':''):''].filter(Boolean).join(' · ');
 $('interpret').textContent=a.note;
 $('relations').innerHTML=a.related.length?'<small>对照</small>'+a.related.map(z=>pairLink(z,pic[z-1].source)).join(''):'';
 $('orientation').hidden=!(i<270&&a.count&&a.test==='L');
 $('orientation').textContent='盲审时看图者不知道哪侧是候选。下文未注明方向的增减按从左到右读，上面的 ΔRGBA 是左减右，符号相反。';
 $('reviewText').innerHTML=a.reviews.map((v,j)=>'<article><b>G'+(j+1)+'　'+['几何与轮廓','光照与倒影','机体与时序'][j]+'</b><p>'+text(v)+'</p></article>').join('');
 if(i>=270)$('views').querySelector('summary').textContent='三份独立观察 · 已知版本';else $('views').querySelector('summary').textContent='三份独立观察 · 原盲审';
 sourceLinks(a);syncUrl(a);modeUpdate();focusPixel();statusImage();
 $('choices').querySelectorAll('button[data-showpair]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.showpair===a.id)));
 if(!canFile)return;
 const loads=sides.map(s=>{let im=new Image();im.src=photoUrl(a,s);return im.decode().then(()=>{if(im.naturalWidth!==a.width||im.naturalHeight!==a.height)throw Error('size');return im})});
 return Promise.all(loads).then(images=>{
  if(ticket!==stamp)return;
  fullImage=true;pending=false;
  sides.forEach((s,i)=>assignImg($('i'+s),images[i].src));focusPixel();statusImage();resizeStage();
 }).catch(()=>{if(ticket!==stamp)return;pending=false;fullImage=false;sides.forEach(s=>assignImg($('i'+s),thumb(a,s)));statusImage();focusPixel();resizeStage()})
}
sel.onchange=()=>loadPair(Number(sel.value));$('prev').onclick=()=>loadPair(currentPair-1);$('next').onclick=()=>loadPair(currentPair+1);
$('diffNext').onclick=()=>{for(let k=1;k<=pic.length;k++){const i=(currentPair+k)%pic.length;if(pic[i].count){loadPair(i);return}}};
function resizeStage(){
 if(!$('lightbox').open)return;
 let div=$('outsideStage'),a=pic[currentPair],w=a.width*(photoMode==='both'?2:1),h=a.height,r=zoomNative?1:Math.min(div.clientWidth/w,div.clientHeight/h);
 $('stage').style.width=Math.max(2,Math.floor(r*w))+'px';$('stage').style.height=Math.max(2,Math.floor(r*h))+'px';
 statusImage()
}
const buttonsRow=$('showMode').parentElement;
$('expand').onclick=()=>{
 const a=pic[currentPair];zoomNative=false;$('lightbox').style.height=Math.max(200,innerHeight-24)+'px';$('lbTitle').textContent=a.id+'　L '+a.left+'　·　R '+a.right;
 $('outsideStage').append($('stage'));$('lbText').before($('wipe'),buttonsRow);
 $('lightbox').showModal();resizeStage();showMarks()
};
$('lightbox').onclose=()=>{
 $('imgstate').before($('stage'),$('wipe'),buttonsRow);$('stage').style.width='';$('stage').style.height='';zoomNative=false;modeUpdate();focusPixel()
};
$('lbClose').onclick=()=>$('lightbox').close();
$('lbNative').onclick=()=>{zoomNative=true;resizeStage();showMarks()};
$('lbFit').onclick=()=>{zoomNative=false;resizeStage();showMarks()};
window.addEventListener('resize',()=>{if(!$('blind').hidden){resizeStage();focusPixel()}});
if(window.ResizeObserver){new ResizeObserver(()=>{if(!$('blind').hidden&&pic[currentPair].count)focusPixel()}).observe($('zL').parentElement);new ResizeObserver(resizeStage).observe($('outsideStage'))}


const sheetSize=12,filters=[['all','全部',a=>true],['diff','全部差异',a=>a.count>0],['phone','iPhone',a=>a.platform==='iPhone'],['mac','Mac 全图',a=>a.platform==='Mac'],['sample','小样',a=>a.platform==='小样'],['candidate','候选变图',a=>a.count&&a.kind==='路线'],['drift','自身波动',a=>a.kind==='自身波动'&&a.count],['diagnosis','探针干扰',a=>a.dense]];
$('sets').innerHTML='<option value="">全部 403 组</option>'+targets.map(([x,y,name],i)=>'<option value="'+i+'">'+pad(x)+'–'+pad(y)+'　'+name+'</option>').join('');
$('quickFilters').innerHTML=filters.map(([k,label,p])=>button(label+' '+pic.filter(p).length,k,'quick')).join('');
function makeGrid(){
 choosePressed('quickFilters','quick',filter);
 let f=filters.find(k=>k[0]===filter)[2],v=$('sets').value,t=$('severity').value,find=$('findPair').value.trim().toLowerCase();
 let [low,high]=v===''?[1,pic.length]:targets[+v],seen=new Set;
 let hits=pic.filter(a=>{
  if(+a.id<low||+a.id>high||!f(a))return false;
  if(find&&![a.id,a.source,a.serial,a.left,a.right,a.place,a.family,a.kind,a.period,a.caption].join(' ').toLowerCase().includes(find))return false;
  if(t&&!({diff:a.count>0,same:a.count===0,tiny:a.peak>=1&&a.peak<=3,mid:a.peak>=4&&a.peak<32,high:a.peak>=32&&a.peak<64,bright:a.peak>=64})[t])return false;
  if($('noRepeat').checked&&seen.has(a.first))return false;
  seen.add(a.first);return true
 });
 let pages=Math.max(Math.ceil(hits.length/sheetSize),1);page=Math.max(0,Math.min(page,pages-1));
 $('pageIndicator').textContent=(page+1)+' / '+pages;
 $('backSheet').disabled=page===0;$('nextSheet').disabled=page>=pages-1;
 $('found').textContent=hits.length+' 组 · '+hits.filter(a=>a.count).length+' 组不同';
 $('choices').innerHTML=hits.length?hits.slice(page*sheetSize,(page+1)*sheetSize).map(a=>
 '<button type="button" data-showpair="'+a.id+'" class="sheet-card" aria-pressed="'+String(a.id===pic[currentPair].id)+'"><span class="num">'+a.id+' · L / R<span>'+a.platform+' · '+a.period+'</span></span><span class="thumbs">'+sides.map(s=>'<img alt="'+a.id+'-'+s+' '+text(who(a,s))+'" src="'+thumb(a,s)+'">').join('')+'</span><span class="sheet-info">'+text(a.source)+' · '+a.serial+'<small>'+(a.count?'<span class="warn">'+int(a.count)+' 点 · 峰值 '+a.peak+'</span>':'像素相同')+(a.id!==a.first?' · 同 '+a.first+(reversedPair(a)?'（反序）':''):'')+'</small></span></button>').join(''):'<div class="notice" style="grid-column:1 / -1">未找到图对。换一个检索词或重置筛选。</div>'
}
function gridStart(){page=0;makeGrid()}
function resetSheet(k){filter=k==='uniqueCand'?'candidate':k;$('sets').value='';$('severity').value='';$('noRepeat').checked=k==='uniqueCand';$('findPair').value='';gridStart()}
$('findPair').oninput=gridStart;['sets','severity','noRepeat'].forEach(k=>$(k).onchange=gridStart);
$('quickFilters').onclick=ev=>{let b=ev.target.closest('[data-quick]');if(!b)return;filter=b.dataset.quick;gridStart()};
$('backSheet').onclick=()=>{page--;makeGrid()};$('nextSheet').onclick=()=>{page++;makeGrid()};
$('resetFilters').onclick=()=>resetSheet('all');$('gridButton').onclick=()=>$('photoBrowser').scrollIntoView({block:'start'});
$('toTopPhoto').onclick=()=>$('gallery').scrollIntoView({block:'start'});
function drawBranch(){
 let c=$('branchGrid'),ct=c.getContext('2d'),vals=d.x1.cells;
 for(let i=0;i<vals.length;i++){ct.fillStyle=['#cdd8dc','#387e7e','#f47c3e'][Number(vals[i])];ct.fillRect(i%128,Math.floor(i/128),1,1)}
 let ex=d.x1.example;
 $('branchTip').textContent='例如 ('+ex.x+', '+ex.y+') 处，原值是 '+ex.hw+'，重建值是 '+ex.reconstructed+'。两者圆整到 '+ex.rounded+'，分支编号却从 '+ex.before+' 变成 '+ex.after+'。'
}
drawBranch();makeGrid();
function openPhotoPage(fn,willSelect=false){
 if($('blind').hidden){
   try{history.pushState(null,'','#blind')}catch{}
   for(const k of Object.keys(nav))$(k).hidden=k!=='blind';
   document.querySelectorAll('#tabs button').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.go==='blind')));
   if(!willSelect)loadPair(currentPair,!$('iL').hasAttribute('src'));
 }
 fn()
}
function jumpToPair(id,where){
 if(!Number.isInteger(id)||id<0||id>=pic.length)return;
 openPhotoPage(()=>{
  if(where){photoMode='wipe';$('marks').checked=true;$('outline').checked=true}
  loadPair(id);
  if(where){let n=pic[id].points.findIndex(p=>p[0]===where[0]&&p[1]===where[1]);if(n>=0){px.value=n;focusPixel()}}
  $('gallery').scrollIntoView({block:'start'});$('pairTitle').focus({preventScroll:true})
 },true)
}
document.addEventListener('click',ev=>{
 let b=ev.target.closest('[data-showpair],[data-photo-section],[data-open-index]');if(!b)return;
 if(b.dataset.showpair){jumpToPair(Number(b.dataset.showpair)-1,b.hasAttribute('data-px')?[Number(b.dataset.px),Number(b.dataset.py)]:null);return}
 openPhotoPage(()=>{
  if(b.dataset.openIndex)resetSheet(b.dataset.openIndex);
  let k=b.dataset.photoSection||'photoBrowser';
  if(k==='x1map')$(k).open=true;
  $(k).scrollIntoView({block:'start'})
 })
});
document.addEventListener('keydown',ev=>{
 if($('blind').hidden||$('lightbox').open||ev.altKey||ev.ctrlKey||ev.metaKey||ev.shiftKey||ev.target.matches('input,select,textarea,button,a,summary'))return;
 if(ev.key==='ArrowRight'||ev.key==='ArrowLeft'){ev.preventDefault();loadPair(currentPair+(ev.key==='ArrowRight'?1:-1));$('gallery').scrollIntoView({block:'start'})}
});

