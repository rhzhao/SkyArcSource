(async function(){
 const log=m=>window.webkit.messageHandlers.results.postMessage(m);
 const check=(v,msg)=>{if(!v)throw new Error(msg)};
 try{
 const url=location.pathname,noDisk=url.includes('/no-files/');
 log(navigator.userAgent+' '+innerWidth+' px '+url);
 const show=async el=>{await el.decode();check(el.naturalWidth>0&&el.complete&&el.offsetWidth>0&&el.offsetHeight>0,el.alt||el.id)};
 if(url.endsWith('/closeups.html')){
  let count=0;
  for(const b of document.querySelectorAll('[data-case]')){
   b.click();
   for(const id of ['strong','crowd']){
    $(id).click();for(let i of document.images){await show(i);count++}
    check(document.documentElement.scrollWidth<=innerWidth+1,'clip overflow');
   }
  }
  check(count===96,'closeups '+count);log('pass: '+count+' close-up and scene image displays');
 }else if(url.endsWith('/photos.html')){
  const all=Array.from(document.images);check(all.length===806,'806 photos');
  for(let i=0;i<all.length;i+=20){await Promise.all(all.slice(i,i+20).map(async(el,j)=>{el.loading='eager';await show(el);check(el.parentElement.getAttribute('href')==='originals/'+el.alt,'href');}));}
  log('pass: '+all.length+' static previews');
 }else{
  let count=0,nspots=0,nsheets=0;
  check(pic.length===403,'gallery');
  for(const i of document.querySelectorAll('.cover-grid img'))await show(i);
  document.querySelector('#tabs [data-go=blind]').click();
  check(!$('blind').hidden,'tab');
  for(let i=0;i<pic.length;i++){
    let a=pic[i];if(i<3)log('loading '+i);await loadPair(i);if(i<3)log('loaded '+i);check(fullImage===!noDisk&&pending===false,a.id+' load source '+$('imgstate').textContent);
    for(const side of ['L','R']){
      const im=$('i'+side);
      await show(im);check(im.alt.startsWith(filename(a,side)),'pair alt '+a.id);
      check(noDisk?im.src===thumb(a,side):(im.naturalWidth===a.width&&im.naturalHeight===a.height&&im.src.endsWith(filename(a,side))),'size '+a.id);
      count++;
    }
    if(a.count){
      for(let k of new Set([a.peakIndex,a.denseIndex])){
       px.value=k;focusPixel();
       for(const side of ['L','R']){let el=$('z'+side);await show(el);check(!el.hidden,'spot hidden');nspots++}
      }
    }
    check(document.documentElement.scrollWidth<=innerWidth+1,'width '+a.id+' '+document.documentElement.scrollWidth);
    if(i%50===49)log(count+' photos')
  }
  resetSheet('all');
  for(;;){
    for(let i of document.querySelectorAll('.sheet-card img')){await show(i);nsheets++}
    if($('nextSheet').disabled)break;
    $('nextSheet').click()
  }
  check(count===806&&nspots===394&&nsheets===806&&page===33,'counts');
  $('showallnear').click();for(let i of document.querySelectorAll('.nearSides img'))await show(i);
  log('pass: '+JSON.stringify({count,nspots,nsheets,pages:page+1,embeddedOnly:noDisk}));
 }
 }catch(err){log('fail: '+String(err)+' '+err.stack)}
})();true;
