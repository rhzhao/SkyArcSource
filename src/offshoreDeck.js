import {sides,tau,white,ice,grey,iron,ink,navy,teal,gold,orange,red,green,glass,light,wood} from './offshoreKit.js'

export function winch(f,x,y,z,k=1){
  f.pipe(iron,x,y+.154*k,z,k*.77,.32*k)
  f.pipe(grey,x,y+.868*k,z,k*.47,1.177*k)
  for(const h of [.417,1.322])f.pipe(iron,x,y+k*h,z,k*.69,.153*k)
  for(let j=0;j<6;j++)f.torus(wood,x,y+(.556+.117*j)*k,z,.509*k,.058*k,Math.PI/2)
  f.pipe(ice,x,y+1.432*k,z,.272*k,.12*k)
}

export function lifering(f,x,y,z,r=.43,angle=Math.PI/2){
  f.torus(orange,x,y,z,r,r*.225,0,angle)
  f.torus(ice,x,y,z,r*1.36,r*.035,0,angle)
  for(const a of [.25,.75,1.25,1.75]){
    const h=Math.sin(Math.PI*a),u=Math.cos(Math.PI*a)
    f.box(white,x+u*r*Math.cos(angle),y+h*r,z-u*r*Math.sin(angle),.713*r,.388*r,.48*r,0,angle,a*Math.PI)
  }
}

// Draw a pitched ladder between successive walkways. The tread spacing
// follows the actual rise of the deck rather than the projected length.
export function stair(f,x,y,z,h,d,w=1.42){
  const steps=Math.ceil(h/.265)
  for(let i=1;i<=steps;i++){
    const t=i/steps
    f.box(ice,x,y+t*h,z+(i-.44)*d/steps,w,.085,Math.abs(d)/steps)
  }
  for(const s of sides){
    const start=[x+s*w*.5,y,z],end=[start[0],y+h,z+d]
    f.rod(iron,start,end,.137)
    f.rail(white,start,end,1.09,1.12,.044)
  }
}

// Roof ventilators with a raised shroud, axial fan and wire grille.
export function vent(f,x,y,z,r){
  f.pipe(iron,x,y+.156,z,r,.32)
  f.pipe(ink,x,y+.325,z,r*.91,.071)
  f.pipe(ice,x,y+.429,z,r*.167,.231)
  for(let i=0;i<7;i++){
    const a=tau*i/7
    f.box(grey,x+r*.496*Math.sin(a),y+.422,z+r*.496*Math.cos(a),r*.228,.042,r*.673,0,a,.303)
  }
  for(const k of [.32,.64,.94])f.torus(ice,x,y+.57,z,r*k,r*.027,Math.PI/2)
  for(const k of sides)f.tube(white,[x+k*r*.682,y+.59,z-r*.682],[x-k*r*.682,y+.59,z+r*.682],.028)
}

export function mast(f,x,y,z,h){
  const at=(dx,dy,dz)=>[x+dx,y+h*dy,z+dz]
  f.pipe(white,x,y+h/2,z,.125,h)
  f.box(iron,...at(0,.576,0),5.47,.154,.29)
  f.box(ice,...at(0,.715,0),2.65,.32,.517)
  for(const s of sides){
    f.rod(iron,at(s*1.51,0,0),at(0,.53,0),.115)
    f.wire(ink,at(s*1.79,0,1.64),at(0,.9,0),.026,.113)
    f.wire(grey,at(0,.956,0),at(s*2.58,.576,0),.024,.17)
    f.pipe(s<0?red:green,...at(s*2.58,.606,0),.158,.318)
  }
  f.ball(light,...at(0,1.015,0),.183)
  for(let i=0;i<3;i++)f.box(white,...at(0,.2+i*.085,0),.91,.078,.12)
}

export function bridgeRoof(f,width,y,z){
  const r=width/2-.37
  for(const side of sides){
    f.rail(white,[-r,y,z+4.73*side],[r,y,z+4.73*side])
    f.rail(white,[side*r,y,z-4.61],[side*r,y,z+4.61])
    f.wire(iron,[side*r*.75,y,z+3.44],[0,y+7.73,z-1],.047,.24)
    f.wire(grey,[side*r*.8,y,z-4.33],[side*3.27,y+4.86,z-1],.045,.32)
    f.pipe(iron,side*9.12,y+1.625,z-2.97,.066,3.25)
    f.ball(light,side*9.12,y+3.36,z-2.97,.201)
    f.torus(ice,side*7.11,y+.573,z-1,1.37,.081,Math.PI/2)
    vent(f,side*3.94,y,z+2.62,.927)
  }
  for(let i=-5;i<5;i++){
    const x=(i+.5)*width*.088
    f.tube(iron,[x-.52,y-.77,z+4.924],[x+.64,y-2.643,z+4.924],.044)
    f.rod(ink,[x+.625,y-1.479,z+4.937],[x+.625,y-3.174,z+4.937],.064)
  }
}

function lifeboat(f,s,z){
  const x=s*12.231
  for(const k of sides){
    const b=z+k*3.03
    f.tube(ice,[s*10,18.65,b],[s*13.16,18.25,b],.13)
    f.pipe(iron,s*13.12,17.21,b,.044,2.01)
    f.tube(ice,[s*13.15,16.32,b],[x,15.32,b],.078)
    f.wire(iron,[x,15.63,b],[s*13.12,17.31,b],.036,.071)
    f.torus(ink,s*13.23,18.16,b,.234,.07,0,Math.PI/2)
  }
  f.box(orange,x,15.716,z,1.82,.857,3.01)
  f.box(ice,x,16.216,z,1.986,.174,3.156)
  for(let j=-1;j<=1;j++)f.box(glass,x+s*.916,15.79,z+.838*j,.131,.463,.654)
  for(let j=-2;j<=2;j++){
    const b=z+j*1.15
    const u=13.702-.062*j*j
    f.tube(white,[s*u,14.31,b],[s*(u-.33),15.246,b],.058)
  }
  f.wire(ice,[x+s*.446,14.382,z-4],[x+s*1.54,14.283,z],.061,.31)
  f.wire(ice,[x+s*1.54,14.283,z],[x+s*.446,14.382,z+4],.061,.31)
}

export function promenade(f){
  bridgeRoof(f,25.47,28.51,29.26)
  for(const s of sides){
    // Slim lintels and split sliding windows on three passenger decks.
    for(let k=0;k<3;k++){
      const y=10.55+k*3.882,z=-5.13+k*.43,w=23.42-k*1.39,d=99.32-k*6.72
      const x=s*(w*.5+.069)
      f.box(ice,x,y+1.24,z,.34,.136,d-3.14)
      f.box(iron,x,y+3.155,z,.37,.174,d-3.14)
      for(let i=-10;i<10;i++){
        const b=z+(i+.5)*(d-4.75)/20
        f.box(white,x,y+2.21,b,.147,1.876,.093)
        f.box(ice,x,y+2.66,b,.156,.062,(d-4.75)/20)
        if((i+10)%3===0)f.box(light,x,y+3.483,b,.178,.146,.756)
      }
      const sx=s*(w*.5-.68)
      const rear=z-d*.5
      if(s===1)f.box(ice,0,y-.16,rear-1.105,w,.379,2.83)
      if(s===1)f.rail(white,[-w*.5,y,rear-2.45],[w*.5,y,rear-2.45],1.38)
      f.rail(white,[sx,y,rear],[sx,y,rear-2.43])
      f.box(glass,sx*.633,y+1.936,rear,.461*w,1.986,.112)
      for(let j=1;j<8;j++)f.box(ice,sx*j/8,y+1.926,rear-.073,.143,2.07,.167)
      lifering(f,sx*.76,y+.79,rear-2.566,.49,0)
    }
    for(let i=0;i<4;i++)lifeboat(f,s,-35.6+i*12.27)
    f.rail(white,[s*10.01,22.36,-47.76],[s*10.01,22.36,28.01],1.301,1.69)
    f.rail(white,[s*11.72,10.85,12.14],[s*11.72,10.85,41.08],1.13)
    for(let j=0;j<5;j++)lifering(f,s*10.08,23.063,-42+11.12*j,.456)
    for(let j=0;j<2;j++){
      const x=s*(3.29+j*3.08)
      winch(f,x,10.35,53.11,1.181)
      f.wire(wood,[x,11.41,53.11],[s*3.53,11.89,60.29],.136,.418)
    }
    // Teak benches, glazed windbreaks and a row of open sun loungers.
    for(let i=0;i<6;i++){
      const z=-43.53+i*4.21
      f.box(white,s*8.37,23.624,z-.967,1.92,1.053,.181,-.289)
      for(let j=0;j<7;j++)f.box(wood,s*8.37,23.36,z+j*.352-1.066,1.954,.102,.31)
      for(const j of sides)f.box(ice,s*8.37+j*.937,23.564,z,.146,.347,2.52)
    }
    f.pipe(ice,s*6.563,23.346,5.81,1.893,.552)
    f.torus(iron,s*6.563,24.64,5.81,2.387,.061,Math.PI/2)
    for(let i=0;i<3;i++)vent(f,s*3.15,22.42,-3.97+i*4.17,1.272)
    for(const k of sides){
      const x=s*4.21+k*1.24
      f.torus(iron,x,33.381,-18.27,1.074,.11,Math.PI/2)
      f.pipe(ink,x,33.894,-18.27,1.116,.79)
    }
    for(let i=0;i<10;i++)f.box(grey,s*7.459,24.188+i*.283,-15.729-i*.071,.166,.129,6.35,-.242)
    f.ladder(ice,s*7.453,22.4,-9.87,5.07,.957)
    stair(f,s*6.863,8.68,-61.31,1.926,4.16,1.626)
    winch(f,s*7.51,8.47,-60.56,1.03)
    // Ramp pivots, hydraulic rams and the two aft embarkation platforms.
    const stern=s*7.61
    f.box(ice,stern,8.54,-64.48,3.033,.273,3.13)
    f.rail(white,[s*8.98,8.695,-65.807],[s*8.98,8.695,-62.958],1.21,1.38)
    f.rail(white,[s*8.98,8.695,-65.807],[s*6.284,8.695,-65.807],1.21,1.38)
    f.pipe(grey,stern,2.248,-66.621,.506,1.734,0,Math.PI/2)
    for(const k of sides){
      f.torus(gold,stern+k*.64,2.248,-66.621,.496,.1,0,Math.PI/2)
      f.tube(iron,[stern+k*.45,2.825,-66.789],[stern+k*.45,5.635,-66.939],.21)
      f.tube(ice,[stern+k*.45,5.632,-66.939],[stern+k*.45,8.272,-66.384],.117)
    }
    f.box(white,stern,8.47,-66.411,2.731,.364,.673)
    f.box(light,stern,8.399,-66.781,1.641,.161,.139)
    lifering(f,stern,9.42,-65.947,.446,0)
    f.ladder(white,s*4.493,8.58,-56.749,3.12,.71)
    for(let j=0;j<3;j++){
      const y=12.518+j*3.88,rear=-54.91+j*3.81
      f.box(white,s*1.299,y,rear-.174,2.369,3.07,.382)
      f.box(teal,s*1.299,y,rear-.412,2.032,2.91,.131)
      f.torus(ice,s*1.299,y+.438,rear-.579,.412,.056)
      f.pipe(glass,s*1.299,y+.438,rear-.57,.362,.146,Math.PI/2)
      f.box(iron,s*.537,y-.277,rear-.514,.35,.076,.134)
    }
    f.box(white,s*10.38,9.538,-57.43,.621,2.215,5.03)
    f.rail(white,[s*10.327,10.63,-59.54],[s*10.327,10.63,-55.07])
  }
  f.rail(white,[-10,22.36,-47.78],[10,22.36,-47.78])
  stair(f,0,22.382,7.437,1.967,4.697)
  // Open-sided canopy on the observation deck.
  for(let j=0;j<6;j++){
    const z=-44+j*3.47
    for(const s of sides)f.pipe(white,s*4.93,24.126,z,.136,3.496)
    f.box(ice,0,25.809,z,10.34,.197,.235)
  }
  for(let i=0;i<22;i++)f.box(wood,-4.87+i*.464,26.067,-35.214,.354,.235,18.72)
  for(const x of [-3.38,0,3.38])for(let i=0;i<4;i++){
    const z=-42.07+i*4.241
    f.pipe(ice,x,23.02,z,.143,1.352)
    f.pipe(wood,x,23.76,z,.819,.167)
    for(const s of sides){
      f.pipe(ice,x,22.757,z+s*1.16,.139,.812)
      f.pipe(teal,x,23.203,z+s*1.16,.428,.147)
    }
  }
  f.box(iron,0,5.29,-66.14,14.812,6.186,.58)
  for(let i=0;i<12;i++)f.box(grey,0,2.41+i*.521,-66.51,14.644,.078,.257)
  for(const s of sides)f.box(gold,s*7.63,5.27,-66.16,.421,6.266,.785)
}

// Cubic waterlines avoid a hard kink in the bow flare. Each vertical band
// follows the changing width between chine, rubbing strake and gunwale.
export function shell(f,len,beam,H,base,deck,trim,stations){
  const small=len<60,step=small?3:5
  const row=(i,t)=>{
    const a=stations[Math.max(0,i-1)],b=stations[i],c=stations[i+1],d=stations[Math.min(i+2,stations.length-1)]
    const hermite=k=>b[k]+t*.5*(c[k]-a[k]+t*(2*a[k]-5*b[k]+4*c[k]-d[k]+t*(-a[k]+3*b[k]-3*c[k]+d[k])))
    return [b[0]+(c[0]-b[0])*t,hermite(1),hermite(2)]
  }
  const belt=[red,red,iron,ink,base,base,base,trim,base]
  let last
  for(let j=0;j<=(stations.length-1)*step;j++){
    const i=Math.min(stations.length-2,Math.floor(j/step))
    const [u,w,h]=row(i,j/step-i),z=len*u,x=w*beam*.5,y=H*h
    const rake=len*.039*Math.max(0,(u-.18)/.32)
    const section=sides.map(s=>[
      [s*x*.34,-H*.82,z-rake],[s*x*.72,-H*.41,z-.92*rake],[s*x*.872,.07*H,z-.78*rake],
      [s*x*.898,.129*H,z-.72*rake],[s*x*.916,.194*H,z-.65*rake],
      [s*x*.944,y*.435,z-.51*rake],[s*x*.962,y*.691,z-.341*rake],
      [s*x*.978,y-.177*H,z-.164*rake],[s*x*.99,y-.101*H,z-.073*rake],[s*x,y,z]
    ])
    for(let k=0;k<belt.length;k++){
      if(last)for(const m of [0,1])f.face(belt[k],last[m][k],section[m][k],section[m][k+1],last[m][k+1])
      if(!last||j===(stations.length-1)*step)
        f.face(belt[k],section[0][k],section[1][k],section[1][k+1],section[0][k+1])
    }
    if(last){
      f.face(deck,last[0][9],last[1][9],section[1][9],section[0][9])
      f.face(iron,last[0][0],last[1][0],section[1][0],section[0][0])
      for(const m of [0,1]){
        const a=last[m][9],b=section[m][9]
        f.tube(white,a,b,small?.078:.141)
        f.tube(iron,last[m][4],section[m][4],small?.043:.105)
        if(u>.274||u<-.373||small||len>150)f.rail(ice,a,b,small?.81:1.29,small?1.68:2.39,small?.029:.054)
      }
    }
    last=section
  }
  if(!small)for(const s of sides){
    // Recessed portholes with bronze rims, and vertical draft marks.
    for(let j=0;j<18;j++){
      const z=(-.229+j*.0228)*len,x=beam*.5*.964*s,y=H*.646
      f.torus(ice,x,y,z,.327,.052,0,Math.PI/2)
      f.pipe(glass,x,y,z,.309,.102,0,Math.PI/2)
    }
    for(let j=0;j<11;j++){
      const x=(.919+.00883*j)*beam*.5*s
      f.box(white,x,H*(.209+.06*j),len*.141,.092,.061,j%2?.43:.78)
    }
  }
}

export function rigging(f){
  for(const s of sides){
    f.wire(iron,[0,33.6,1.92],[s*3.45,22.15,1.92],.037,.059)
    f.tube(ice,[s*3.45,22.15,1.92],[s*2.78,2.43,1.26],.046)
    f.tube(ice,[s*3.45,22.15,1.92],[s*2.78,2.43,-3.44],.037)
    f.tube(iron,[0,22.15,1.92],[s*2.76,2.43,3.6],.043)
    f.wire(grey,[s*2.69,2.582,-8.41],[2.17,5.32,-11.614],.041,.087)
    f.wire(ice,[s*2.54,2.61,5.78],[-1.76,3.73,12.48],.034,.094)
    f.wire(ice,[s*2.61,2.62,-6],[0,6.23,1.92],.031,.095)
    for(let j=0;j<4;j++){
      const z=-4.24+1.69*j
      f.box(ice,s*2.043,3.91,z,.133,1.172,.144)
      f.box(glass,s*3.008,1.597,z,.211,.411,.951)
    }
    for(let j=0;j<2;j++)winch(f,s*2.126,2.548,-6.82-2.064*j,.446)
    winch(f,s*2.247,2.56,3.897,.333)
    winch(f,s*1.523,2.983,9.214,.251)
    f.tube(iron,[s*1.63,3.187,9.143],[s*.236,3.467,12.047],.046)
    f.box(white,s*1.883,2.89,-8.713,1.041,.823,4.77)
    f.box(teal,s*1.883,3.334,-8.713,.983,.176,4.59)
    f.tube(iron,[s*1.172,2.517,7.31],[s*.31,3.341,12.57],.069)
  }
  f.pipe(white,0,3.28,-7.13,.148,1.621)
  f.torus(wood,0,4.16,-7.42,.782,.055)
  for(let j=0;j<8;j++)f.tube(ice,[0,4.16,-7.42],[.782*Math.sin(j*tau/8),4.16+.782*Math.cos(j*tau/8),-7.42],.034)
  f.rail(white,[-2.235,2.63,-13.08],[2.235,2.63,-13.08],.874,1.61,.034)
  lifering(f,1.16,3.086,-13.21,.287,0)
  for(let j=0;j<8;j++){
    const x=(j%4-1.5)*.916,z=2.26-Math.floor(j/4)*2.18
    f.box(iron,x,4.769,z,.863,.113,1.95)
    f.box(glass,x,4.84,z,.794,.05,1.847)
  }
  f.torus(ice,0,32.14,1.92,.25,.044,Math.PI/2)
}

export function cargoDeck(f){
  bridgeRoof(f,31.98,33.07,-62)
  for(const s of sides){
    for(let j=0;j<4;j++){
      const y=12.56+j*3.89
      f.rail(white,[s*13.154,y,-73.55],[s*13.154,y,-58.39])
      f.rail(white,[s*.22,y,-58.321],[s*13.154,y,-58.321])
      f.box(ice,s*6.55,y-.23,-58.396,13.207,.24,1.482)
      f.box(white,s*10.74,y+1.796,-58.51,1.67,3.43,.284)
      f.box(glass,s*10.74,y+2.31,-58.367,1.31,1.15,.126)
      lifering(f,s*13.279,y+.73,-61,.43)
    }
    f.ladder(ice,s*13.354,11.93,-72.43,16.41,1.13)
    for(let j=0;j<7;j++)f.torus(ice,s*13.38,14.96+j*1.94,-72.72,.697,.042,Math.PI/2)
    for(let j=0;j<6;j++)f.box(ink,s*5.131,28.71+j*.724,-76,.153,.427,6.255)
    winch(f,s*4.77,13.96,69.04,1.536)
    winch(f,s*7.21,11.377,-82.47,1.421)
    f.wire(wood,[s*4.77,15.54,69.04],[s*1.531,15.67,82.01],.166,.655)
    f.wire(iron,[0,28,71.83],[s*9.33,13.91,66.782],.063,.382)
    f.wire(iron,[0,28,71.83],[s*4.33,14.56,80.782],.055,.31)
  }
}

// Only exposed faces carry corrugations, hinges, door locks and corner castings.
export function container(f,x,y,z,i,j,top,color){
  if(Math.abs(j)===3){
    const s=Math.sign(j)
    for(let n=0;n<19;n++)
      f.box(color,x+s*1.921,y,z-6.02+n*.668,.138,2.949,.211)
    for(const k of sides)f.box(ice,x+s*1.947,y+k*1.533,z,.127,.116,13.414)
  }
  if(top)for(let n=0;n<17;n++)f.box(color,x,y+1.656,z-5.97+n*.747,3.427,.072,.171)
  if(i===0||i===7){
    const face=i===0?-1:1,rear=z+6.818*face
    f.box(iron,x,y,rear,.06,3.19,.115)
    for(const s of sides){
      f.box(ice,x+s*1.811,y,rear,.094,3.22,.163)
      for(const k of sides){
        const dx=x+s*.937+k*.574
        f.tube(ice,[dx,y-1.506,rear+.063*face],[dx,y+1.506,rear+.063*face],.052)
        f.box(iron,dx,y-.697,rear+.112*face,.316,.121,.184)
        f.box(ice,x+s*1.778,y+k*1.476,rear+.051*face,.235,.233,.173)
      }
    }
  }
}
