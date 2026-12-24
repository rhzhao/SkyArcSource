from pathlib import Path as P
import os
s=(P(os.environ['P'])/'patch.py').read_text().replace('F5 R3','F5 R4')
s=s.replace(r'no_direct_sun\(g\);$',r'no_direct_sun\(g\);[ \t]*$')
s=s[:s.index('        body,n =')]+r'''        matches = list(re.finditer(r'\b'+re.escape(src)+r'\b', _mask(body)))
        if not matches:
            raise ValueError('F5 missing field '+src)
        for m in reversed(matches):
            body=body[:m.start()]+dst+body[m.end():]
    return body


'''+s[s.index('def _hash'):]
s=s.replace('afterglow wash_phase','''afterglow wash_phase
sky_from marine_drift moon_water room_light street_lux district_normal detail_sun
town_sun crown_sun flight_sun district_shadow architectural_surface building_eclipse
nativeAny nativeHit''')
s=s[:s.index('LIGHT =')]+r'''
# Canonicalize only declared temporaries, retaining lexical scopes and use edges.
# A height temp may legitimately shadow or be shadowed by an inner spray temp.
def _land_key(text,solar):
    scopes=[{}]
    token=re.compile(r'[{}]|\b(?:_e[0-9]+|'+re.escape(solar)+r')\b')
    decl=re.compile(r'\b(?:bool|int|uint|float|metal::float[234](?:x[234])?)\s+$')
    count=0
    def rename(m):
        nonlocal count
        name=m[0]
        if name=='{':
            scopes.append({})
        elif name=='}':
            scopes.pop()
        elif decl.search(text[max(0,m.start()-40):m.start()]):
            if name in scopes[-1]:
                raise ValueError('F5 duplicate temporary')
            count+=1
            scopes[-1][name]='$temp'+str(count)
            return scopes[-1][name]
        else:
            for scope in reversed(scopes):
                if name in scope:
                    return scope[name]
            raise ValueError('F5 unbound temporary '+name)
        return name
    return _hash(' '.join(token.sub(rename,text).split()))


def _bed_decl(mask):
    return _one(mask,r'^[ \t]*float\s+(\w+)\s*=\s*(bed)\(p_72\.xz, height_tex\);')


def _pass_key(src):
    # Ignore comments only, retaining string literals and preprocessor line boundaries.
    clean=_TRIVIA.sub(lambda m:' ' if m[0].startswith('/') else m[0],src)
    return _hash('\n'.join(x.rstrip() for x in clean.splitlines() if x.strip()))


'''+s[s.index('def _key'):]
s=s[:s.index('    result = {name:_key')]+r'''    river = get('district_paving')
    result = {'river':_key(_project(_body(river,BRANCHES[0][2]),'f5_river',solar))}
    sea = _one(masked,r'^struct sea_vsInput \{')
    result['sea-suffix']=_key(src[sea.start():])
'''+s[s.index('    for name in DEPENDENCIES:'):]
s=s[:s.index('    _one(land_mask,re.escape(\'        float')]+r'''    gate = _one(land_mask,re.escape(BRANCHES[1][2]))
    end = _end(land_mask,gate.end()-1)
    result['lake-and-prelude']=_land_key(land_mask[:end+1],solar)
    _bed_decl(land_mask[gate.end():end])
    _one(land_mask,r'metal::fwidth\(s_22\.local\)')
    _one(_mask(river),r'float k_6 = metal::rint\(a_8\.w\);')
    if len(re.findall(r'\bdistrict_paving\s*\(',masked))!=2 or not re.search(r'\bdistrict_paving\s*\(',land_mask):
        raise ValueError('F5 district dispatch drift')
    return result


'''+s[s.index('def _m3'): ]
s=s.replace(r"re.search(r'(?m)^\s*// duo219 F5\b',src)",r"re.search(r'//[ \t]*duo219\b',src)").replace("    if _hash(src) in expected['pass']:", "    if _pass_key(src) in expected['pass']:")
s=s[:s.index('def transform_height')]+r'''def _height(src,mode,prefetch):
    if not _active(src,mode):
        return src
    land=_function(src,'landscape')
    body=_body(land,BRANCHES[1][2])
    decl=_bed_decl(_mask(body))
    # Change only the callee, preserving anonymous producer name and all comments.
    line=body[decl.start():decl.start(2)]+'f5_bed'+body[decl.end(2):decl.end()]
    helper='inline '+_replace(_function(src,'bed'),'float bed(','float f5_bed(')
    if prefetch and mode=='on':
        new='\n'+line+body[:decl.start()]+body[decl.end():]
    else:
        new=body[:decl.start()]+line+body[decl.end():]
        if mode=='on':
            helper=_text('height.metal')
    tag='prefetch' if prefetch else 'height'
    return _insert(src,land,helper,_replace(land,body,new),tag+' '+mode)


def transform_height(src: str, mode='on') -> str:
    return _height(src,mode,False)


def transform_prefetch(src: str, mode='on') -> str:
    return _height(src,mode,True)


ARMS = {'material':transform,'height':transform_height,'prefetch':transform_prefetch}


'''+s[s.index('def frozen'):]
P('patch.py').write_text(s)
