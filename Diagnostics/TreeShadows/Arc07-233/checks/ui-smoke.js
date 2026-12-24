const found=new Set(),expected=imgs.size;
let tested=0, marks=0, curves=0;
function ensure(ok,label){if(!ok)throw new Error(label)}
try{
 for(const option of Array.from($('mode').options)){
   const key=option.value;
   for(const time of (key==='daylight'?['day']:['day','dusk'])){
     for(const name of (['devvisit','revisit'].includes(key)?['park']:views)){
       $('mode').value=key;$('mode').dispatchEvent(new Event('change'));
       if(key!=='daylight')$('period').querySelector('[data-v="'+time+'"]').click();
       if(!['devvisit','revisit'].includes(key))$('views').querySelector('[data-v="'+name+'"]').click();
       ensure(pair[0].view===name&&pair[1].view===name&&pair[0].period===time,'view or period');
       if(key==='daylight')ensure(pair[1].period==='dusk'&&pair.every(p=>p.variant==='A1'),'daylight');
       if(key==='phone'||key==='mac')ensure(pair[0].variant==='Dev'&&pair[1].variant==='A1','renderer');
       if(key.endsWith('old'))ensure(pair[0].state==='after'&&pair[1].state==='before','old');
       if(key.endsWith('visit'))ensure(pair[0].sha256===pair[1].sha256,'visit');
       for(let i=0;i<2;i++){
         const a=$(i?'b':'a'),img=$(i?'right':'left');
         ensure(a.href===img.src&&a.innerText.startsWith(pair[i].id),'pair link');found.add(pair[i].id);
       }
       for(const b of $('show').querySelectorAll('[data-v]')){b.click();ensure(+$('wipe').value===+b.dataset.v,'slider')}
       if(!$('spotbox').hidden)for(const b of Array.from($('spots').children)){b.click();ensure(!$('pin').hidden&&$('spotnote').textContent.includes('3×3'),'focus');$('reset').click();ensure($('pin').hidden,'reset');marks++}
       tested++;
     }
   }
 }
 for(let i=0;i<2;i++){
   $('chartperiod').children[i].click();
   for(let j=0;j<=60;j++){$('scrub').value=j;trace();ensure(!$('curve').innerHTML.includes('NaN')&&!$('frameStats').textContent.includes('NaN'),'trace');curves++}
 }
 ensure(found.size===expected&&$('gallery').children.length===expected,'all pictures');
 console.log('PASS '+tested+' pairs, '+marks+' zoom points, '+curves+' chart values, '+found.size+' unique PNG links');
}catch(err){console.error(err.stack||String(err))}
