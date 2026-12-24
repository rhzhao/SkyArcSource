from pathlib import Path
for n in ['patch.py','check.py','assemble.sh','check_trials.py','profile/check_profile.py']:
    p=Path(n)
    s=p.read_text().replace('F6 R5','F6 R6').replace('MSL/R4/M1','MSL/R5/M1')
    if n=='patch.py':
        s=s.replace("'graphics/src/apple/frame.rs', 'graphics/src/apple/trace.rs'", "'graphics/src/apple/frame.rs', 'graphics/src/apple/inputs.rs', 'graphics/src/apple/trace.rs'")
        pos=s.index('def dispatch(')
        s=s[:pos]+r'''def _protected_slots(code):
    # Only direct integer arguments. Do not evaluate aliases, macros or casts.
    literal = (r'(0x[0-9a-fA-F_]+|0o[0-7_]+|0b[01_]+|[0-9][0-9_]*)'
               r'(?:[ui](?:8|16|32|64|128|size))?')
    counts = {5: 0, 12: 0}
    for arg in re.findall(r'set_fragment_texture\(([^,]*),', code):
        while arg.startswith('(') and arg.endswith(')'):
            arg = arg[1:-1]
        match = re.fullmatch(literal, arg)
        if match:
            value = match[1].replace('_', '')
            slot = int(value, 0 if value.startswith(('0x', '0b', '0o')) else 10)
            if slot in counts:
                counts[slot] += 1
        elif arg.endswith('::PAINT_49') or arg == 'PAINT_49':
            counts[12] += 1
    return counts


'''+s[pos:]
        a=s.index('    for pat in (r\'set_fragment_texture')
        b=s.index('    for start, stop',a)
        s=s[:a]+r'''    _require(_protected_slots(src) == _protected_slots(ref), 'depth or paint slot drift')
    for pat in (r'set_fragment_texture\(slot,', r'\(5,self\.jet_depth\('):
        _require(len(re.findall(pat,src))==len(re.findall(pat,ref)), 'shadow slot drift')
    _require(_function(src,'send') == _function(ref,'send'), 'Globals upload drift')
'''+s[b:]
    if n=='check.py':
        s=s.replace("next(p for p in HERE.parents if (p/'baseline/A1.sha256').is_file())","Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02')")
        pos=s.index("    print('extra caster")
        s=s[:pos]+'''    anchor = 'self.bind(e, &rev, t);'
    assert reference.count(anchor)==1
    protected = ['0b101','0o5u64','0x_0_5_u64','00_5usize','(0b_0101_u32)',
                 '12','012u64','0xC','0x_0c_u64','0b11_00','0o14u64','slot::PAINT_49']
    unrelated = ['0b100','0o15u64','0x1_5','1_20u64']
    for copies, src in enumerate([reference,reference+draw],1):
        def override(arg):
            return src.replace(anchor,anchor+' e.set_fragment_texture('+arg+', None);')
        for arg in protected:
            expect_error(patch.dispatch,override(arg),pipe,reference)
        for arg in unrelated:
            assert patch.dispatch(override(arg),pipe,reference)==copies
        print('dispatch copies',copies,'rejected',protected,'accepted',unrelated)
    expect_error(patch.dispatch,reference.replace('e.set_fragment_bytes(1,','e.set_fragment_bytes(2,'),pipe,reference)
'''+s[pos:]
    p.write_text(s)
p=Path('profile/proof.py')
p.write_text(p.read_text().replace("Path(__file__).resolve().parents[5] / 'baseline'","Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/baseline')"))
p=Path('check_groups.py')
s=p.read_text()
i=s.index("            if branch!='rough':")
j=s.index('    raw=',i)
s=s[:i]+'''            for n,data in by_name.items():
                old=(check.D/'reviews/R5/F6/input/F6'/dest.relative_to(HERE)/n).read_bytes()
                assert data==old,(branch,mode,n)
'''+s[j:]
s=s.replace('R4 four active sources per existing set identical after restoring two derivative locals','R5 all 45 files byte-identical')
p.write_text(s)
