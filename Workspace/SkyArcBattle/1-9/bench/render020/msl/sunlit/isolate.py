"""Factor the 020 day S candidate into independent upper-bound and interval changes."""
from . import patch

def substitute(s, a, b):
    assert s.count(a) == 1
    return s.replace(a, b)

def factors(d):
    s = patch.shadow(d)
    # Reject the extra (incorrect) sample at +24576 if x+24576 rounds up.
    # Production did not previously sample q, only the original p.
    s = substitute(s, '    uint limits = static_cast<uint>(blocks[cell.x',
        '    if (metal::any(cell >= metal::uint2(768u))) return false;\n    uint limits = static_cast<uint>(blocks[cell.x')
    begin=s.index('    if (sun.y > 0.0001)',s.index('float town_sun('))
    end=s.index('    const float fade = ',begin)
    sweep=s[begin:end]
    # L uses just the split query. H uses just the shorter distance, R changes neither.
    l = substitute(s,sweep,'')
    # H and R inline the original city_query, with the original 966 metre knee,
    # 1150 miss and original nearest-hit fallback distance preserved.
    tail_start=s.index('    // 近段任意命中',end)
    tail=s[tail_start:s.index('\n}',tail_start)]
    rewrite="""    metal::float2 first = nativeAny(o, sun, reach, 0.58, nativeScene);
    if (first.y < 0.0) return 1.0;
    float distance = first.x;
    if (first.x > near_edge) distance = nativeHit(o, sun, 1150.0, 0.58, nativeScene).x;
    return 1.0 - ((0.94 * (1.0 - metal::smoothstep(0.84 * 1150.0, 1150.0, distance))) * fade);"""
    h=substitute(s,tail,rewrite)
    r=substitute(h,sweep,'')
    # O overlaps the two intervals by 1 m on the far end; it does not change the
    # fade. A near hit always goes through the exact 966..1150 formula.
    o=substitute(l,'nativeHit(o, sun, reach, near_edge, nativeScene)','nativeHit(o, sun, reach, near_edge - 1.0, nativeScene)')
    return dict(S=s,L=l,H=h,R=r,O=o)
