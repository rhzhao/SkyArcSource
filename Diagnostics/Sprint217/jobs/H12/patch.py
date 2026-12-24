"""217 H12. Partition the five detail-sun boxes by world z."""
from hashlib import sha256
import re

KEYS = ("detail_z",)
INPUTS = {
    'hardware': '909b0d731ccdcc2eb97f24c457deef017dc63df2db8660d8afba75bb1ca1361a',
    'daylight': 'e312480f2438e47838093572b08475987f0b3e21530d366dbc619f364737894a',
    'clear_dusk': '6dcaa77721ff839609842e60b3ad0039d881b34b07dd3eb41ec740c8c50d4c34',
    'nocturnal': '01fbe86d9bfd5b4b7a94444bb51f62463270cc5dcce93a6c62286518aaa74931',
    'night': 'f537edea2d1c3a2d2b9d2cb1a18ffdd06d520094f8b82ec4af7e7431fd0a647a',
}

def apply(src: str) -> str:
    if sha256(src.encode()).hexdigest() not in INPUTS.values():
        raise ValueError('H12 requires an unchanged M03stable library')
    if src.count('float detail_sun(') != 1:
        raise ValueError('detail_sun definition')
    start = src.index('float detail_sun(')
    block = src[start:src.index('\n}\n', start)+3]
    if sha256(block.encode()).hexdigest() != '9a19e5d488856a1b1a6e34a0bc03a2469e2a872c2f82961cb6e26434d1f68c9c':
        raise ValueError('detail_sun body')
    old, = [line for line in block.splitlines() if 'metal::abs(q_17 -' in line]
    if src.count(old) != 1:
        raise ValueError('detail box union')
    a,b,c,d,e = re.findall(r'metal::all\(metal::abs\(q_17 - metal::float2\([^)]+\)\) < metal::float2\([^)]+\)\)', old)
    new = f"""        // H12. Keep all strict face tests. Splits are in empty gaps.
        bool h12_inside;
        if (q_17.y < -3500.0f) {{
            h12_inside = q_17.y < -6000.0f ? {e} : {d};
        }} else if (q_17.y < 8800.0f) {{
            return 1.0;
        }} else if (q_17.y < 10000.0f) {{
            h12_inside = {c};
        }} else {{
            h12_inside = q_17.y < 16000.0f ? {b} : {a};
        }}
        if (!h12_inside) {{"""
    return src.replace(old, new, 1)
