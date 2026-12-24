"""Additional offline Arc07 Uniforms checks, after the unchanged v7 validator.

The v7 validator supplies the frozen Nora knots and checks the other 125 words.
Tests may supply archived GP words. The public guard has no 221-derived expected
words and cannot promote a synthetic test to a measured capture.
"""
import hashlib
import json
import math
from pathlib import Path
import struct

ROUTE_SHA='40cf46d37263ba76e1772f428dd420054f9e41faeb6aaca968142cc9f0a45c5d'
SLOTS=(*range(92,103),*range(104,112),*range(120,144),*range(148,168),*range(184,188))
STATIC={
    93:0.,94:0.,95:0.,98:-.012,99:5.52,100:0.,101:0.,102:0.,106:0.,
    108:0.,109:0.,110:0.,111:0.,
    **dict(enumerate([1160.,6200.,47.,1620.,116.,17.,174.,1640.,1190.,370.,0.,0.],120)),
    134:-0.,137:-0.,138:-0.,139:.57,148:7.3,149:0.,150:0.,151:1.,
    152:0.,154:0.,156:0.,157:0.,160:0.,161:0.,162:0.,163:0.,164:0.,166:0.,
    184:300.,185:1538.,186:780.,187:32.
}
ROUTE_WORDS=(104,107,132,133,136,167)
DYNAMIC=(92,96,97,105,135,140,141,142,143,153,155,158,159,165)
COLUMNS=('speed','mach','agl','gear','throttle')

def require(ok,message):
    if not ok:raise ValueError(message)

def bit(value):
    return struct.unpack('<I',struct.pack('<f',value))[0]

def f32(value):
    return struct.unpack('<f',struct.pack('<f',value))[0]

def checked_route():
    path=Path(__file__).resolve().with_name('route230.json')
    require(path.is_file() and not path.is_symlink() and path.stat().st_nlink==1,'Missing frozen route')
    data=path.read_bytes()
    require(hashlib.sha256(data).hexdigest()==ROUTE_SHA,'Changed Build 230 route')
    result={i:columns for i,*columns in json.loads(data)}
    require(len(result)==123 and len(SLOTS)==67 and
            sorted((*STATIC,*ROUTE_WORDS,*DYNAMIC))==list(SLOTS),'Wrong route or coverage partition')
    return result

ROUTE=checked_route()

def vertical_and_speed(knots,index):
    """Match route/nora.rs::fly's 120 Hz tick rounding and at() polynomial."""
    t=f32(f32((index+60)*4/120.)-2.)
    a,b=next((x,y) for x,y in zip(knots,knots[1:]) if x[0]<=t<=y[0])
    h=b[0]-a[0]
    u=(t-a[0])/h
    p=[]
    v=[]
    for j in range(3):
        c0,c1,c2=a[1][j],h*a[2][j],.5*h*h*a[3][j]
        d,e,f=b[1][j]-c0-c1-c2,h*b[2][j]-c1-2*c2,h*h*b[3][j]-2*c2
        c3,c4,c5=10*d-4*e+.5*f,-15*d+7*e-f,6*d-3*e+.5*f
        p.append(f32(c0+u*(c1+u*(c2+u*(c3+u*(c4+u*c5))))))
        v.append(f32((c1+u*(2*c2+u*(3*c3+u*(4*c4+u*5*c5))))/h))
    x,y,z=(f32(k*k) for k in v)
    return p[1],v[1],f32(math.sqrt(f32(f32(x+y)+z)))

def check_words(n,index,binding,row):
    """A rejection screen. Exactness for integrated simulation state is unproved."""
    require(type(index) is int and index in ROUTE,'Unknown Uniforms frame')
    require([row[key] for key in COLUMNS]==ROUTE[index],f'Wrong Build 230 route fields {index}')
    main=binding['main']['globals']
    mirror=binding['mirror']['globals']
    u=n['floats232'](main,192)
    n['floats232'](mirror,192)
    require(all(main[k]==mirror[k] for k in range(32,192) if k not in (81,87)),
            f'Main/mirror Uniforms bits differ {index}')
    for k,value in STATIC.items():
        require(main[k]==bit(value),f'Wrong static Uniforms[{k}] at {index}')
    y,vy,speed=vertical_and_speed(n['KNOTS'],index)
    require(main[132]==main[85]==bit(y) and main[167]==bit(vy),f'Wrong route altitude or climb {index}')
    require(main[104]==main[136]==bit(speed) and f'{speed:.3f}'==row['speed'],
            f'Wrong engine or panel speed {index}')
    require(main[107]==main[133] and f'{u[107]:.3f}'==row['agl'] and f'{u[95]:.4f}'==row['gear']
            and f'{u[139]:.4f}'==row['throttle'],f'Wrong height, gear or lever {index}')
    # Active Arc07 with neutral controls. Keep the narrow historical operating
    # envelope separate from the relations supplied by f230. Neither proves an
    # integrated reference for the 14 dynamic words.
    require(abs(u[92])<.02 and main[96]==main[97] and abs(u[96]+.42*u[92])<1e-7,
            f'Wrong control or stabilator {index}')
    require(abs(u[135])<.02 and .95<u[143]<1.10 and abs(u[165])<.02 and
            0.<float(row['mach'])<.88 and y<1660.,f'Unexpected aero or mist state {index}')
    spool=u[105]
    require(.70<spool<.80 and abs(u[141]-(62.+38.*spool**.58))<.0001 and
            abs(u[153]-(415.+475.*spool**.85))<.001 and
            .93999<=u[140]/(27.+73.*spool**.78)<=1.03501,f'Wrong power or engine state {index}')
    require(4300.<u[155]<4500. and u[158]>0. and u[159]>0. and
            main[142]==bit(u[155]/8200.) and abs(u[155]-sum(u[156:160]))<=.001,
            f'Wrong tank or fuel fraction {index}')
    return u[155],u[140]

def step(prior,index,current,alerts):
    # Empirical outlier screen, not an exact engine reference. GP221's 34
    # sampled positions show a decreasing fan signal, below 0.12 points/s.
    # v9 records this uncalibrated trend without treating it as evidence.
    if prior is not None:
        j,(old_fuel,old_fan)=prior
        fuel,fan=current
        require(index>j and fuel<old_fuel,f'Fuel failed to decrease at {index}')
        if not 0.<old_fan-fan<=.16*(index-j)/30.:
            alerts.append(dict(code='unverified_fan_trend',previous=j,index=index,
                               previous_n1=old_fan,current_n1=fan,
                               change_per_s=(fan-old_fan)*30./(index-j)))
    return index,current

def packet(folder,n,period,rows):
    expected=[i for i,*rest in n['expected232'](period)]
    seen=[]
    prior=None
    alerts=[]
    with (folder/'data/capture232.jsonl').open() as stream:
        for line in stream:
            entry=n['strict232'](line)
            i=entry['index']
            require(len(seen)<len(expected) and i==expected[len(seen)],'Changed Uniforms sequence')
            current=check_words(n,i,entry['binding'],rows[i+60])
            prior=step(prior,i,current,alerts)
            seen.append(i)
    require(seen==expected,'Missing Uniforms frames')
    return dict(frames=len(seen),route_sha256=ROUTE_SHA,common_words_screened=len(SLOTS),
                static_words=len(STATIC),route_words=list(ROUTE_WORDS),
                simulation_words_without_independent_reference=list(DYNAMIC),
                fan_trend_calibrated=False,fan_warning_threshold_per_s=.16,fan_warnings=alerts,
                complete_simulation_verified=False,world_generation_authenticated=False)
