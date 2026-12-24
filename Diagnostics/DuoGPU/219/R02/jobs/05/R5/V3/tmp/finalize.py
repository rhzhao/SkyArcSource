from pathlib import Path
p=Path('test_receipt.py')
s=p.read_text()
i=s.index("    # V1's own verifier")
j=s.index("    code=code.replace('String::from",i)
s=s[:i]+'''    # Retain the actual R5 V1 verifier, including its own read/CRC and shape checks.
    v1=static_check.plan(False)['v219.rs']
    consts=''.join(x+'\\n' for x in v1.splitlines() if x.startswith(('const FRAMES:', 'const HEADER:')))
    snapshot=v1[v1.index('use std::os::unix::fs::MetadataExt;'):v1.index('// Close even an empty trial')]
    code+='\\n'.join([])  # The V3 module is still open at this point.
    code=code.replace('mod v3 {','mod geometry {pub mod v219 {use std::io;'+consts+snapshot+'}}\\nmod v3 {')
''' +s[j:]
s=s.replace("    code+='\\n'.join([])  # The V3 module is still open at this point.\n","")
s=s.replace("    print('221c I2 stages permits missing callback, V3 rejects it. Seen zero accepted only as undisplayed. Production finalization CPU cases passed.')","    print('Synthetic V1 + V3 closure rejects absent callbacks, bad CRC, requested, partial, pending and early end. Seen zero only as undisplayed.')")
p.write_text(s)
p=Path('patch.py')
s=p.read_text().replace("if 'EDGE_ENABLED: bool = false' not in v1:","if 'EDGE_ENABLED: bool = false' not in v1 or 'fn verify_final219(' not in v1:").replace("raise ValueError(\"V remains sealed\")","raise ValueError(\"V remains sealed, R5 V1 final verifier required\")")
s=s.replace('    if "fn verify_final219(" in v1:\n        additions["v3.rs"]','    additions["v3.rs"]')
s=s.replace('''    render=one(render,fail,fail+"""
                if super::v3::launched() {
                    self.abort_v3("render target allocation failed");
                    if let Some(t)=trial.as_mut(){t.interrupt();}
                }""")''','''    if render.count('// V1 target failure in fixed diagnostics.')!=1:
        raise ValueError('V1 missing interrupt for target failure')
    render=one(render,fail,fail+"""
                if super::v3::launched() {
                    self.abort_v3("render target allocation failed");
                }""")''')
s=s.replace('''    mod=one(mod,'self.gpu.abort_v3("trial ended before seal"); self.trial = None;', 
            'let v1_ok = geometry::v219::finish();''','''    mod=one(mod,'self.gpu.abort_v3("trial ended before seal"); self.trial = None;',
            'let v1_ok = matches!(lab218::arm(),lab218::Arm::VO|lab218::Arm::VS) && geometry::v219::finish();''')
p.write_text(s)
