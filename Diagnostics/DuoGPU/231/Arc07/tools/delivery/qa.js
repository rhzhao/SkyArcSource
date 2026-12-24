(function(){
 const errors=[], info={}, navkeys=Object.keys(nav), q=(s)=>[...document.querySelectorAll(s)];
 function need(ok,h){if(!ok)errors.push(h);info.checks=(info.checks||0)+1}
 function tab(name){window.testTab=name;activate(false)}
 function integrity(id){
  const bad=$(id).innerText.match(/.{0,8}(?:NaN|undefined|Infinity|[Oo]bject Object|[Nn]ull).{0,12}/g);
  need(!bad,'#'+id+' '+bad);
  need(document.documentElement.scrollWidth<=innerWidth+1,id+' overflow '+document.documentElement.scrollWidth+' > '+innerWidth);
 }
 function click(id,check){let n=0;q('#'+id+' button').forEach((b,i)=>{b.click();need(b.getAttribute('aria-pressed')==='true',id+i);check(b,i);n++});return n}
 function change(id,check){let n=0,x=$(id);for(let op of x.options){if(op.disabled)continue;x.value=op.value;x.onchange();check(op);n++}return n}
 function slide(id,check){let r=$(id);for(let v of [r.min,r.max,Math.floor(+r.max/2)]){r.value=v;r.oninput();check(r.value)}}
 try{
  for(let k of navkeys){tab(k);need(navkeys.filter(id=>!$(id).hidden).join()==k,k);for(let d of q('#'+k+' details'))d.open=true;integrity(k)}
  tab('overview');info.rounds=click('rounds',(b,i)=>{need($('round').innerText.includes('R'+b.dataset.round),i);integrity('overview')});
  tab('phone');info.cuts=click('cut',()=>integrity('phone'));info.win=change('win',()=>integrity('phone'));info.stage=change('stagewin',()=>integrity('phone'));slide('bt',()=>integrity('phone'));
  need(q('#ledger tbody tr').length===11,'ledger');
  tab('detail');
  info.history=click('priorTime',b=>click('priorMetric',b=>{
    const x=q('#priorVal tbody tr');need(x.length===3&&x[1].innerText.includes('66 / 66'),'history');integrity('detail')
  }));
  info.stations=click('whichStation',s=>{click('whichLayer',m=>{
   let ex=e.dist[s.dataset.key+m.dataset.key],sum=0;
   change('whichBand',o=>{let len=q('#oldDots>circle').length;need(len>0,o.value+' empty');if(o.value!=='all')sum+=len;else need(len===ex.pts.length,'all');
    slide('oldIndex',v=>{need($('pin').getAttribute('transform'),'pin');integrity('detail')})});
   need(sum===ex.pts.length,'band sum');
  })});
  info.pages=click('pagenav',b=>integrity('detail'));info.grain=click('grain',b=>change('hintwin',o=>integrity('detail')));
  info.layers=click('layers',b=>{slide('sampleNum',()=>integrity('detail'))});
  tab('teams');info.roles=0;info.groups=click('groupbar',(b,i)=>{let c=q('#team .member').length;info.roles+=c;need(c===e.teams[i][2].length,'members');integrity('teams')});
  tab('archive');info.filters=click('filters',(b,i)=>{need(q('#disposition .auditLine').length===e.decisions[b.dataset.key].length,'disposition');integrity('archive')});
  tab('blind');info.gallery=0;$('gridButton').click();need(!$('choices').hidden,'grid open'); for(const set of q('#sets button')){set.click(); info.gallery+=click('choices',(b,j)=>{let i=Number(b.dataset.key),a=pic[i];need(Number(sel.value)===i&&a.count===a.points.length,'id'+i);
   for(let side of ['L','R']){let fn=a.id+'-'+side+'.png';need($('o'+side.toLowerCase()).href.endsWith('/'+fn)&&$('i'+side).alt.startsWith(fn),'path'+fn)}
   if(a.count){slide('px',v=>{need($('diffLabel').innerText.includes(a.points[Number(v)][0]+', '+a.points[Number(v)][1]),'pixel'+i)})}
   integrity('blind')
  })}
  sel.value='1';sel.onchange();$('prev').click();need(currentPair===0,'prev');$('next').click();need(currentPair===1,'next');
  $('marks').click();slide('reveal',()=>integrity('blind'));
  $('gridButton').click();need($('choices').hidden,'grid closed');
  for(let i=0;i<pic.length;i++){
   const want=(pic.slice(i+1).concat(pic.slice(0,i)).find(a=>a.count));
   currentPair=i;$('diffNext').click();need(want.id===pic[currentPair].id,'next changed '+i);
  }
  for(let n=270;n<274;n++){
   tab('detail');
   $('whichStation').querySelector('[data-key="'+(n<272?'575':'322')+'"]').click();
   $('whichLayer').querySelector('[data-key="'+(n%2?'post':'main')+'"]').click();
   const b=$('comparePair');need(+b.dataset.showpair===n+1,'number to gallery');
   slide('oldIndex',v=>{const p=pic[n].points.find(p=>p[0]===+b.dataset.px&&p[1]===+b.dataset.py);
    let row=e.dist[n<272?'575'+(n%2?'post':'main'):'322'+(n%2?'post':'main')].pts[+v];
    need(p&&p.slice(2,5).every((q,i)=>q===row[4][i]-row[5][i]),'pin to gallery '+n);
    let lastPt=pic[n].points.at(-1);
    $('location-panel').dispatchEvent(new CustomEvent('focusdot',{detail:lastPt}));
    need(+b.dataset.px===lastPt[0]&&+b.dataset.py===lastPt[1],'gallery to pin '+n);
   })
  }
  tab('blind');
  $('onlyMotion').checked=false;$('onlyMotion').onchange();need(q('#motion tbody tr').length===240,'motion');$('onlyMotion').click();info.md=q('#motion tbody tr').length;
  need(info.gallery===275&&info.cuts===4&&info.rounds===6&&info.roles===23,'count');
 } catch(err){errors.push(String(err),err.stack?.slice(0,260))}
 console.log(JSON.stringify({info,errors:errors.slice(0,5)}));
 document.querySelector('main').hidden=true;let r=document.createElement('p');r.textContent=JSON.stringify({info,errors:errors.slice(0,6)});r.style.overflowWrap='anywhere';document.body.appendChild(r);
})();
