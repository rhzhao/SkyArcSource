from pathlib import Path
p=Path('tools/dashboard.py')
s=p.read_text().replace("    html=(base/","""    if (base/'restored.csv').exists():
        info={r['id']:r for r in read(base/'raw/174-backall/flight.csv')}
        records['restored']=[dict(**r,scene=info[r['id']]['scene'],alt=round(float(info[r['id']]['y'])),period=info[r['id']]['period']) for r in data('restored')]
    else:records['restored']=[]
    html=(base/""")
p.write_text(s)
p=Path('tools/view.html')
s=p.read_text().replace(' .plate #after{',' .plate #after{').replace('.plate #after{','.plate #after,.plate #archiveAfter{')
s=s.replace('<details><summary>采集与复查方法</summary>',"""<details id="archive"><summary>全航线 01–56 · 172 与恢复版 174 原图对照</summary>
<p id="restoreText"></p><div class="strip"><label>机位 <select id="restoreCam"></select></label><a target="_blank" id="oldLink"></a><a target="_blank" id="backLink"></a></div>
<p class="lim" id="restoreInfo"></p>
<div class="plate"><img id="archiveBefore" alt="172 原图"><img id="archiveAfter" alt="174 原图"><div class="pivot" id="archivePivot"></div><span id="oldLab" class="legend"></span><span id="backLab" class="legend right"></span></div>
<div class="lim"><input type="range" min="0" max="100" value="50" id="archiveSlider" aria-label="向左看 174，向右看 172"></div>
</details>
<details><summary>采集与复查方法</summary>""")
s=s.replace('update()\n</script>',"""function compareVersions(){
 const item=data.restored[el('restoreCam').selectedIndex];if(!item)return;
 el('restoreInfo').textContent=item.id+' · '+item.scene+' · 高度 '+item.alt+' m · 变化 '+item.changed+' 像素 · 最大差 '+item.max+'/255 · '+(item.sha172===item.sha174?'两份原始文件的 SHA-256 相同':'文件哈希不同');
 for(let [key,link,lab,pic] of [['172','oldLink','oldLab','archiveBefore'],['174','backLink','backLab','archiveAfter']]){
    el(lab).textContent=item.id+'　'+key;el(link).textContent=key+' · '+item.id+'.png';
    el(link).href=el(pic).src=item['build'+key];
 }
}
el('restoreText').textContent='同编号文件完全一致 '+data.restored.filter(q=>q.sha172===q.sha174).length+' / '+data.restored.length+'。差异见 '+data.restored.filter(q=>q.sha172!==q.sha174).map(q=>q.id+' 号').join('、')+'。上方实验仅测六个机位，这一栏为完整画质恢复复查。';
for(let item of data.restored)el('restoreCam').add(new Option(item.id+'　'+['白天','黄昏','落日','夜间'][+item.period]+' · '+item.scene,item.id));
el('archive').ontoggle=()=>{if(el('archive').open)compareVersions()};
el('restoreCam').onchange=compareVersions;
el('archiveSlider').oninput=e=>{el('archiveAfter').style.clipPath='inset(0 0 0 '+e.target.value+'%)';el('archivePivot').style.left=e.target.value+'%'};
update()
</script>""")
p.write_text(s)
