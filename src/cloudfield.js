import bytes from '../assets/billows.bin'
import detail from '../assets/noise.bin'

// Two profiles across Y, three down Z. The largest texture dimension is
// 192, within the WebGL 2 minimum. Keep 128 × 64 × 64 voxels per cloud.
export const width=128,height=64,depth=64
const slice=width*height,count=slice*depth
export const stride=slice*2
export const offset=form=>(form%3)*depth*stride+(form>=3?slice:0)
const profiles=[
  // Tower with a shelf at the lifting level, an off-centre head and outriders.
  [[60,14,31,38,9,20],[33,17,30,18,12,15],[91,15,30,21,10,14],
    [51,25,31,21,17,19],[61,38,32,17,14,14],[56,48,29,12,10,11],
    [70,43,36,12,10,10],[81,23,37,19,13,13],[38,31,37,12,11,12],
    [21,13,36,13,7,10],[106,12,32,12,6,10],[71,18,17,14,10,12]],
  // Detached low scud, torn into uneven cells along a common base.
  [[21,22,38,13,11,16],[35,20,35,17,12,16],[44,33,32,12,16,13],
    [56,25,26,11,13,16],[79,19,34,16,10,18],[84,29,32,12,12,12],
    [100,21,28,15,13,17],[109,29,22,9,10,13],[61,19,39,19,8,12],
    [15,16,19,9,6,9],[69,32,13,8,8,8],[33,23,15,9,9,9]],
  // Two rising cells with a saddle between them. One leans downwind and
  // exposes a deep re-entrant above the broad lower shelf.
  [[63,14,32,36,9,18],[29,15,27,17,9,13],[94,16,30,19,10,14],
    [39,27,29,16,15,16],[31,37,28,13,10,13],[72,23,35,19,14,19],
    [80,35,34,16,16,15],[89,46,31,14,11,14],[78,47,36,11,12,10],
    [53,19,44,14,11,11],[107,15,29,13,8,9],[16,14,39,10,7,9]],
  // A long shelf with a windswept cap and a thin lower skirt.
  [[60,20,29,45,12,19],[29,24,35,19,10,15],[95,24,28,21,9,14],
    [60,30,32,34,13,22],[84,33,30,26,11,15],[76,42,29,23,10,14],
    [93,43,24,15,7,10],[37,30,30,21,12,17],[21,23,29,14,6,14],
    [19,15,39,9,5,12],[81,16,43,21,8,11],[110,25,25,12,6,11]],
  // A broken line of cells. The broad gap between the detached left bank
  // and the denser right cell stays visible when viewed from below.
  [[23,23,39,15,12,17],[34,31,33,13,14,14],[28,38,32,9,10,12],
    [43,19,30,12,8,16],[70,21,23,15,12,14],[84,29,33,17,15,20],
    [88,38,31,12,14,12],[102,25,36,14,10,16],[113,20,30,9,7,12],
    [62,18,42,10,7,10],[71,31,38,9,8,13],[46,22,17,9,6,10]]
]
function sculpt(field,form,lobes,shape){
  const start=offset(form),seed=form>2?form*97:0
  shape.fill(0)
  // Add smaller bubbles around each cap. Only touch its local voxel bounds.
  function lobe(cx,cy,cz,rx,ry,rz){
    for(let z=Math.max(2,Math.floor(cz-rz));z<=Math.min(61,cz+rz);z++){
      const az=1-((z-cz)/rz)**2
      for(let y=Math.max(2,Math.floor(cy-ry));y<=Math.min(61,cy+ry);y++){
        const a=az-((y-cy)/ry)**2
        if(a<=0)continue
        const row=slice*z+y*width
        for(let x=Math.max(2,Math.floor(cx-rx));x<=Math.min(125,cx+rx);x++){
          shape[row+x]=Math.max(shape[row+x],a-((x-cx)/rx)**2)
        }
      }
    }
  }
  // Match projected coverage to each profile's predecessor without
  // moving the tower centres or flattening the cells along the view.
  const scale=[1,1,1,.86,.88,.97][form]
  for(const [x,y,z,sx,sy,rz] of lobes){
    const rx=sx*scale,ry=sy*scale
    lobe(x,y,z,rx,ry,rz)
    for(let i=0;i<11;i++){
      const a=i*2.4+x+seed,b=i/10-.14,r=Math.sqrt(1-b*b)*.79
      const radius=(3.8+(i*7+x)%19*.21)*scale
      lobe(x+rx*r*Math.cos(a),y+ry*b,z+rz*r*Math.sin(a),radius,form===4?radius*.58:radius*.91,radius)
    }
  }
  // Skewed projections of the existing tile break up the surface in 3D.
  for(let z=0;z<depth;z++)for(let y=0;y<height;y++)for(let x=0;x<width;x++){
    const i=z*slice+y*width+x
    if(!shape[i])continue
    const a=detail[4*(((4*x+z+seed)&511)+512*((y*6-z)&511))]
    const b=detail[4*(((5*z-y+seed)&511)+512*((4*y+x)&511))]
    const c=detail[4*(((8*x+3*y+seed)&511)+512*((z*9+x)&511))+1]
    const surface=shape[i]-(form===3?.39:.35)+.0027*(a+b+c-395)
    field[4*(start+i+z*slice)]=Math.round(255*Math.max(0,Math.min(1,surface*2.6))*Math.min(1,(y-2)*.20,(61-y)*.25))
  }
}
// Store overhead and two oblique light transmittances. March the two
// diagonals by propagating one slice at a time from the sunward (-Z) side.
// This avoids casting a secondary ray per view sample on the phone.
function illuminate(field,start){
  const sky=new Float32Array(width*depth).fill(1)
  // The clear outer border stays at full irradiance. Never pull the
  // shadow of a neighbouring row around the edge of a slice.
  const left=new Float32Array(slice).fill(1),right=new Float32Array(slice).fill(1)
  for(let z=0;z<depth;z++){
    for(let y=height-1;y>=0;y--)for(let x=0;x<width;x++){
      const i=4*(start+z*stride+y*width+x),j=x+z*width
      field[i+1]=Math.round(sky[j]*255)
      sky[j]*=1-field[i]*.00071
    }
    // Read the previous slice from the two packed channels. Empty voxels
    // transmit the light through crevices between the overlapping caps.
    for(let j=0;j<slice;j++){
      const i=4*(start+z*stride+j)
      field[i+2]=Math.round(left[j]*255)
      field[i+3]=Math.round(right[j]*255)
    }
    for(let y=1;y<height-1;y++)for(let x=1;x<width-1;x++){
      const j=y*width+x
      const i=4*(start+z*stride+j)
      const transmission=(1-field[i]*.00057)/255
      left[j]=(.47*field[i+2]+.32*field[i-4+2]+.21*field[i+4*width+2])*transmission
      right[j]=(.47*field[i+3]+.32*field[i+4+3]+.21*field[i+4*width+3])*transmission
    }
  }
}

// Pre-integrate both directions through each volume for the distant layer.
// Width stays fixed and horizontal strips have clear margins for filtering.
// Each RGBA texel contains opacity, skylight and two directional exposures.
function project(field,form,sheets){
  const base=offset(form)
  for(let side=0;side<2;side++){
    const start=base+(side?0:(depth-1)*stride)
    const step=4*(side?stride:-stride)
    for(let j=0;j<slice;j++){
      let t=1,sky=0,left=0,right=0,i=4*(start+j)
      for(let z=0;z<depth&&t>.01;z++,i+=step){
        if(!field[i])continue
        const a=t*field[i]*.00077
        t-=a
        sky+=a*field[i+1];left+=a*field[i+2];right+=a*field[i+3]
      }
      if(t>.999)continue
      const k=4*((form*2+side)*slice+j)
      sheets[k]=Math.round((1-t)*255)
      sheets[k+1]=Math.round(sky/(1-t))
      sheets[k+2]=Math.round(left/(1-t))
      sheets[k+3]=Math.round(right/(1-t))
    }
  }
}
let cache
export function cloudField(){
  if(cache)return cache
  const field=new Uint8Array(4*count*6),sheets=new Uint8Array(4*slice*12)
  const shape=new Float32Array(count)
  // Preserve the corridor's density exactly at its original resolution.
  for(let z=0;z<depth;z++)for(let j=0;j<slice;j++)field[4*(z*stride+j)]=bytes[2*(z*slice+j)]
  for(const [i,profile] of profiles.entries())sculpt(field,i+1,profile,shape)
  for(let form=0;form<6;form++){
    illuminate(field,offset(form))
    project(field,form,sheets)
  }
  return cache={field,sheets}
}

