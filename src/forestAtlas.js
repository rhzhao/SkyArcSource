import * as T from 'three'
import {treeSpecies} from './forestModels.js'

// Each column belongs to one species. Rows hold the side elevation, overhead
// silhouette, a leafy spray and a denser patch for the interior of the crown.
// Red stores local light, green marks bark. All colours are applied in the shader.
export function forestAtlas(r){
  const canvas=document.createElement('canvas')
  canvas.width=treeSpecies.length*256;canvas.height=1024
  const c=canvas.getContext('2d')
  const branch=document.createElement('canvas')
  branch.width=branch.height=256
  const source=branch.getContext('2d')
  const color=(v,bark=0)=>'rgb('+Math.round(v)+','+bark+',0)'
  function line(x,y,u,v,w,l,wood=0){
    c.strokeStyle=color(l,wood);c.lineWidth=w;c.beginPath()
    c.moveTo(x,y);c.lineTo(u,v);c.stroke()
  }
  // Long terminal tips and side lobes break the clean outlines of the
  // broadleaf clusters. Use the simpler shape for shaded interior leaves.
  const lobes=[[-.86,0],[-.58,-.72],[-.19,-.41],[.12,-1],[.35,-.37],[1.12,0],
    [.34,.31],[.08,.94],[-.23,.41],[-.58,.7]]
  function leaf(x,y,w,l,maple){
    c.fillStyle=color(l)
    const h=w*(.36+.55*r()),a=r()*Math.PI
    if(w<8){
      c.beginPath();c.ellipse(x,y,w,h,a,0,2*Math.PI);c.fill()
      return
    }
    const u=Math.cos(a),v=Math.sin(a)
    c.beginPath()
    if(maple){
      for(const [dx,dy] of lobes)c.lineTo(x+w*u*dx-h*v*dy,y+w*v*dx+h*u*dy)
    }else{
      c.moveTo(x-u*w,y-v*w)
      c.quadraticCurveTo(x-h*v*1.7,y+h*u*1.7,x+u*w,y+v*w)
      c.quadraticCurveTo(x+h*v*1.5,y-h*u*1.5,x-u*w,y-v*w)
    }
    c.fill()
    line(x-u*w*.82,y-v*w*.82,x+u*w*.76,y+v*w*.76,.81,l*1.23)
  }
  function tuft(x,y,radius,light,maple){
    for(let i=0;i<34;i++){
      const a=i*2.4,d=radius*Math.sqrt(r())
      leaf(x+Math.cos(a)*d,y+Math.sin(a)*d,radius*(.14+.32*r()),light*(.66+.56*r()),maple)
    }
  }
  function feathers(){
    line(128,255,128,7,3,122)
    for(let j=0;j<51;j++){
      const t=(j+r())/52,y=250-226*t,s=j%2?1:-1
      const dx=s*(63+46*r())*Math.pow(Math.sin(Math.PI*(.05+.94*t)),.56)
      const dy=-11-Math.abs(dx)*(.32+.28*r())
      const light=90+85*r()+36*t
      line(128,y,128+dx,y+dy,4,light)
      for(let k=0;k<19;k++){
        const u=k/19,x=128+dx*u,v=y+dy*u
        line(x,v,x+s*(4+r()*12),v-3+(k%2?-1:1)*(5+14*r())*(1-.55*u),2.2+r()*3,light*(.75+.51*r()))
      }
    }
  }
  for(let k=0;k<treeSpecies.length;k++){
    const conifer=k%4<2,poplar=k===3,cedar=k===4,larch=k===5,willow=k===7
    c.save();c.translate(k*256,512)
    c.beginPath();c.rect(2,2,252,252);c.clip()
    if(conifer)feathers()
    else{
      for(let i=0;i<97;i++){
        const a=i*2.4,d=93*Math.sqrt(r())
        tuft(128+Math.cos(a)*d,128+Math.sin(a)*d,15+18*r(),119+61*r()-d*Math.sin(a)*.37,k===2)
      }
    }
    c.restore()
    source.clearRect(0,0,256,256)
    source.drawImage(canvas,k*256,512,256,256,0,0,256,256)
    c.save();c.translate(k*256,768)
    c.beginPath();c.rect(0,0,256,256);c.clip()
    for(let i=0;i<130;i++)tuft(254*r(),254*r(),15+17*r(),102+94*r(),k===2)
    c.restore()
    // Reuse the same feathers and leaf clusters in the distant silhouettes.
    function stamp(x,y,w,h,a,l){
      c.save();c.translate(x,y);c.rotate(a);c.globalAlpha=l
      c.drawImage(branch,-w*.5,conifer?-h:-h*.5,w,h)
      c.restore()
    }
    for(let overhead=0;overhead<2;overhead++){
      c.save();c.translate(256*k,256*overhead)
      c.beginPath();c.rect(3,3,250,250);c.clip()
      if(!overhead){
        line(128,253,128,53,5,134,255)
        line(128,251,128,187,7,107,255)
      }
      if(conifer){
        const bottom=k===0?209:cedar?201:larch?173:166
        for(let i=0;i<88;i++){
          const f=1-i/92,a=i*2.4,length=(.73+.29*r())*Math.pow(f,k===0?.72:cedar?.39:.46)
          if(overhead)stamp(128,128,length*80,length*126,a,.88)
          else{
            const y=18+(cedar?.1*Math.round(f*10):f)*(bottom-18),side=Math.cos(a)
            stamp(128,y,10+(larch?21:37)*length,9+Math.abs(side)*111*length,
              Math.sign(side)*(cedar?1.4+r()*.11:1.32+r()*.41),.92)
          }
        }
        if(!overhead)stamp(128,50,30,47,0,1)
      }else{
        for(let i=0;i<49;i++){
          const a=i*2.4,d=Math.sqrt(r())*85
          const x=128+d*Math.cos(a),y=overhead?128+d*Math.sin(a):
            poplar?176-i*2.84:willow?82+d*Math.sin(a)*.54:99+d*Math.sin(a)*.76
          const u=poplar&&!overhead?128+(x-128)*(.67+.36*Math.sin(i*.067)):x
          if(!overhead&&i<10)line(128,190,u,y,3,116,255)
          stamp(u,y,67+r()*30,56+r()*38,a,.97)
          if(willow&&!overhead){
            const tail=67+r()*79
            for(let j=0;j<5;j++)stamp(u+Math.cos(a)*.056*tail*j,y+j*tail*.201,
              14+r()*13,41+r()*25,Math.sin(a)*.15,.91)
          }
        }
      }
      c.restore()
    }
  }
  const tex=new T.CanvasTexture(canvas)
  tex.anisotropy=2
  return tex
}
