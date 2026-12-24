"""Additional 020 diagnostic functions for derivatives.py; these never enter a bundle."""
def derivative_checks(src, debug):
    dy = 'metal::float3 _e3 = metal::dfdy(p_35);'
    dx = 'metal::float3 _e4 = metal::dfdx(p_35);'
    footprint = 'metal::float3 _e54 = metal::fwidth(s_22.local);'
    for pattern in (dx,dy,footprint):
        assert src.count(pattern)==1
    # Reconstruct the orientation from raster position. For a covered pixel, the
    # x neighbour has id xor 1, and the y neighbour has id xor 2 in its quad.
    # Helper lanes must take part, even when no fragment survives for that lane.
    def raw(field, axis):
        m=1 if axis=='x' else 2
        return (f'((metal::quad_shuffle_xor(metal::float3({field}), (ushort){m})'
                f' - metal::float3({field})) * ((metal::uint(s_22.clip.{axis}) & 1u) ? -1.f : 1.f))')
    marker='metal::float3 _e22 = district_normal(s_22.n, s_22.local, s_22.part == 3.5, g);'
    assert src.count(marker)==1
    nbegin = src.index('metal::float3 district_normal(')
    nend = src.index('\n}',nbegin)+2
    norm=src[nbegin:nend]
    def replace(normal,width):
        s=src
        if normal:
            custom = norm.replace('district_normal(','district_quad(\n    metal::float4 clip020,')
            custom = custom.replace('metal::dfdy(p_35)',raw('p_35','y').replace('s_22.clip','clip020'))
            custom = custom.replace('metal::dfdx(p_35)',raw('p_35','x').replace('s_22.clip','clip020'))
            s=s[:nend]+'\n'+custom+s[nend:]
            s=s.replace(marker,marker.replace('district_normal(','district_quad(s_22.clip, '))
        if width:
            x,y=raw('s_22.local','x'),raw('s_22.local','y')
            s=s.replace(footprint,f'metal::float3 _e54 = metal::abs({x}) + metal::abs({y});')
        return s
    def bytes_of(field, shift):
        return debug(f'metal::float3((as_type<metal::uint3>(metal::float3({field})) >> {shift}u) & 255u) / 255.0f')
    return dict(D=src,local_lo=bytes_of('s_22.local',0),local_hi=bytes_of('s_22.local',8),
                pos_lo=bytes_of('s_22.p',0),width_bits=bytes_of('_e54',8),
                quadN=replace(True,False),quadW=replace(False,True),
                quadNW=replace(True,True),repeat=src)
