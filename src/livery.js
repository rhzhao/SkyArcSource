import * as T from 'three'

// Four padded atlas rows, drawn once. Canvas and shader use the same row order.
export function lettering(){
  const c=document.createElement('canvas')
  c.width=c.height=1024
  const g=c.getContext('2d')
  const navy='#112338',saffron='#ff7512'
  function slash(x,y,w,h,colour){
    g.fillStyle=colour
    g.beginPath()
    g.moveTo(x,y);g.lineTo(x+w,y)
    g.lineTo(x+w-h*.27,y+h);g.lineTo(x-h*.27,y+h);g.fill()
  }
  g.textAlign='center'
  g.fillStyle=navy
  g.font='italic 900 192px Helvetica Neue, Arial, sans-serif'
  g.fillText('SKYARC',512,184,945)
  slash(82,207,704,15,navy)
  slash(799,207,92,15,saffron)
  slash(904,207,47,15,saffron)
  g.fillStyle=navy
  g.font='bold 183px Menlo, monospace'
  g.fillText('SA-07',550,450,766)
  slash(115,317,47,133,saffron)
  slash(174,317,22,133,navy)
  g.fillStyle='#eff7fa'
  g.font='bold italic 201px Helvetica Neue, Arial, sans-serif'
  g.fillText('07',516,704,481)
  slash(677,563,45,140,saffron)
  slash(349,563,25,140,saffron)
  g.fillStyle=navy
  g.font='bold 103px Menlo, monospace'
  g.fillText('SKYARC',538,906,808)
  slash(147,938,732,12,navy)
  slash(121,826,57,83,saffron)
  const t=new T.CanvasTexture(c)
  t.flipY=false;t.anisotropy=4
  return t
}
