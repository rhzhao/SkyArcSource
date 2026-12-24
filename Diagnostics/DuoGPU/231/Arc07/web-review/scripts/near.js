const closeExamples=[
 [11,'P1B · 函数常量','6 点中 5 点只差 1 级。铺面上的变化放大后也很难辨别。'],
 [17,'TILE · 拆分绘制','近楼窗格右图比左图更暗。两边楼体的边缘仍连续。'],
 [27,'229 FT · 东岸窗上缘','1,488 点里有 752 点只差 1 级。窗口上沿的色调略有不同。'],
 [271,'旧 F · 同一帧重画','左翼下屋檐的一点从暖白变成蓝灰。这里两边都是旧 F。'],
 [279,'228 FB · 玻璃窗带','最强点在 (589, 1148)。同帧左下的路面也有微差。'],
 [293,'221 V · 白天裁剪','临水公寓的窗格里有一个亮度变化较大的点。'],
 [296,'221 V · 黄昏裁剪','与 293 同坐标，此处右图更暗。两个时段单独比较。'],
 [313,'225 P · 计数探针','仅作为诊断干扰对照。无探针的 312 与 A 同图。'],
 [318,'D3 · 单断点','变化集中在上方楼群。最强点与 003 影像中的一个变化位置相同。'],
 [333,'X2 · 60 B 首次回放','550 号机位主色差 7 点，后续三次同一机位没有复现。'],
 [343,'X2 · 同轨回放','534 号机位窗格有一处红通道变亮，其他点更弱。'],
 [388,'N · 法线记录复画','左垂尾外侧楼群中，3 个差点里有 1 个由暗变亮。']
];
function buildClose(){
 $('nearExamples').innerHTML=closeExamples.map(([k,title,ex])=>{
  const a=pic[k-1],p=a.points[a.peakIndex],xy=cropName(a,a.peakIndex),colors=a.rgb[a.peakIndex];
  const glass=sides.map((s,i)=>{
   let name=a.id+'-'+s;
   return '<span><b>'+name+'　'+text(who(a,s))+'</b><span class="window"><img alt="'+name+' 最强差点局部" src="'+clipAt(a,s,xy.join('_'))+'" style="left:calc(50% - '+(p[0]-xy[0]+.5)*4+'px);top:calc(50% - '+(p[1]-xy[1]+.5)*4+'px)"></span><span class="rgb"><span style="background:rgb('+colors.slice(i*3,i*3+3).join(',')+')"></span>'+colors.slice(i*3,i*3+3).join(' · ')+'</span></span>'
  }).join('');
  return '<button class="nearExample" data-showpair="'+a.id+'"><span class="nearTitle"><strong>'+a.id+'　'+title+'</strong><small>'+a.platform+' ↗</small></span><span class="nearSides">'+glass+'</span><span class="narration"><strong>峰值 '+a.peak+'</strong>　'+ex+'</span></button>'
 }).join('');
}
buildClose();
$('clipReticle').onchange=()=>$('nearExamples').classList.toggle('cross',$('clipReticle').checked);
$('showallnear').onclick=()=>{
 const open=$('nearExamples').classList.toggle('entire');
 $('showallnear').textContent=open?'收起其余局部 ↑':'再看 6 组局部 ↓';$('showallnear').setAttribute('aria-expanded',String(open))
};
$('strengthBars').innerHTML=[['same','完全一致',0,0],['tiny','峰值 1–3',1,3],['mid','4–31',4,31],['high','32–63',32,63],['bright','64–255',64,255]].map(([id,label,l,h])=>{
 const n=pic.filter(a=>a.peak>=l&&a.peak<=h).length;
 return '<button class="metricBtn" data-level="'+id+'"><span>'+label+'</span><b>'+n+' 组</b><span class="meter"><span style="width:'+n*100/pic.length+'%"></span></span></button>'
}).join('');
$('strengthBars').onclick=ev=>{
 const b=ev.target.closest('[data-level]');if(!b)return;
 resetSheet('all');$('severity').value=b.dataset.level;gridStart();$('photoBrowser').scrollIntoView({block:'start'})
};

