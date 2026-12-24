"""Tiny WGSL-subset -> Python translator for the M03 terrain functions."""
import re
def strip_comments(s): return re.sub(r'//[^\n]*', '', s)
def split(s):
    toks, buf, depth = [], '', 0
    for ch in s:
        if ch == '(' : depth += 1
        if ch == ')' : depth -= 1
        if depth == 0 and ch in ';{}':
            if buf.strip() or ch != ';': toks.append((buf.strip(), ch))
            buf = ''
        else: buf += ch
    if buf.strip(): toks.append((buf.strip(), ';'))
    return toks
def expr(e):
    e = e.replace('&&', ' and ').replace('||', ' or ')
    e = re.sub(r'!(?!=)', ' not ', e)
    e = re.sub(r'(?<![\w.])(abs|max|min|all|any)\(', lambda m: m.group(1)+'_(', e)
    e = re.sub(r'\btrue\b','True',e); e = re.sub(r'\bfalse\b','False',e)
    e = re.sub(r'(?<![\w.])(\d+\.\d*|\.\d+|\d+)(e-?\d+)?u?(?![\w])', lambda m: f'F({m.group(1)}{m.group(2) or ""})', e)
    e = e.replace('[F(0)]','[0]').replace('[F(1)]','[1]').replace('[F(2)]','[2]')
    return e
def translate(src, wrap_returns=None):
    out, ind = [], 0
    pend_else = False
    for text, ch in split(strip_comments(src)):
        t = ' '.join(text.split())
        pad = '    ' * ind
        if ch == '{':
            if t.startswith('fn '):
                m = re.match(r'fn (\w+)\((.*)\)(->.*)?$', t)
                args = [a.split(':')[0].strip() for a in m.group(2).split(',') if a.strip()]
                out.append(f'{pad}def {m.group(1)}({", ".join(args)}):')
            elif t.startswith('struct '):
                raise ValueError('struct inline')
            elif t.startswith('else if '):
                out.append(f'{pad}elif {expr(t[8:])}:')
            elif t == 'else':
                out.append(f'{pad}else:')
            elif t.startswith('if '):
                out.append(f'{pad}if {expr(t[3:])}:')
            else: raise ValueError('open: ' + t)
            out.append('    ' * (ind + 1) + 'pass')
            ind += 1
        elif ch == '}':
            if t: out.append(pad + stmt(t, wrap_returns))
            ind -= 1
        else:
            if t: out.append(pad + stmt(t, wrap_returns))
    return '\n'.join(out)
def stmt(t, wrap):
    if t.startswith('return'):
        v = expr(t[6:].strip())
        return f'return {wrap % v}' if wrap else f'return {v}'
    m = re.match(r'(let|var|const) (\w+)\s*=(.*)$', t)
    if m: return f'{m.group(2)}={expr(m.group(3))}'
    m = re.match(r'([\w.]+)\s*([-+*/])=(.*)$', t)
    if m: return f'{m.group(1)}={m.group(1)}{m.group(2)}({expr(m.group(3))})'
    m = re.match(r'([\w.]+)\s*=(.*)$', t)
    if m: return f'{m.group(1)}={expr(m.group(2))}'
    return expr(t)
