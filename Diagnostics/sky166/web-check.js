
const q=id=>document.getElementById(id), shots=[...document.querySelectorAll('article')];
function filterShots(){
  let count=0;
  for(const x of shots){
    const ok=['scene','period'].every(k=>!q(k).value||q(k).value===x.dataset[k])&&(q('city').getAttribute('aria-pressed')==='false'||x.dataset.city==='1');
    x.hidden=!ok;
    if(ok)count++;
  }
  q('total').textContent=count?count+' 张':'无匹配项，请重置';
  if(document.querySelector('nav').getBoundingClientRect().top<=1)document.querySelector('nav').scrollIntoView();
}
for(const k of ['scene','period'])q(k).onchange=filterShots;
q('city').onclick=()=>{q('city').setAttribute('aria-pressed',q('city').getAttribute('aria-pressed')==='false');filterShots()};
q('clear').onclick=()=>{q('period').value=q('scene').value='';q('city').setAttribute('aria-pressed','false');filterShots()};
