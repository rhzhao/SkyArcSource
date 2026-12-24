from pathlib import Path
import os
I=Path(os.environ['O'])/'I2'
guard=(I/'ledger_guard.py').read_text()
guard=guard.replace('barrier(', '_v219_only(').replace('def ledger_receipt(', 'def _i2_check(').replace('def ledger_files(', 'def _i2_files(')
guard=guard.replace("    return state['seal'],expires","    return state['seal'],expires if expires is not None else now+5")
guard=guard.replace("        if line.startswith(", "        if line.startswith(")
guard=guard.replace("    if any(s.startswith((", "    if any(any(token in s for token in (")
guard=guard.replace('    return json.loads(raw,object_pairs_hook=fields)',"""    def invalid(s):
        raise ValueError('Non-finite ledger value')
    return json.loads(raw,object_pairs_hook=fields,parse_constant=invalid)""")
body=(I/'ledger_patch.py').read_text()
body=body[body.index('def transform('):body.index('def change(')]
body=body.replace("(HERE/'ledger_guard.py').read_text()", "_helpers()").replace("P['sub'](","one(").replace("compile(src,FLIGHT,'exec')","compile(src,'duo-flight.py','exec')")
body=body.replace("if not undo and ('V219 closed' in src", "if not undo and ('Duo219 closed' in src or 'def ledger_receipt(' in src or 'V219 closed' in src")
body=body.replace("    guard=",'''    if not (src.index(start)<src.index(deadline)<src.index(read)<src.index("# Keep the console attached")<
            src.index("device', 'copy', 'from",src.index(start))<src.index(copied)<src.index(waited)):
        raise ValueError('Unexpected collector copy order')
    guard=''')
body=body.replace("            expires = None",'''            expires = None
            snapshot = b'' ''').replace("snapshot = b'' ", "snapshot = b''")
body=body.replace("                    snapshot=log.read_bytes()","""                    latest=log.read_bytes()
                    if not latest.startswith(snapshot):
                        raise RuntimeError('Log replaced before collection')
                    snapshot=latest""")
body=body.replace("    compile(src,",'''    compile(src,''')
body=body.replace("            if ledger:\n                status=proc.poll()\n                tail=log.read_bytes()", "            if ledger:\n                status=proc.poll()\n                tail=log.read_bytes()")
body=body.replace("    return transform(flight)", """    result=transform(flight)
    if transform(result,True)!=flight:
        raise ValueError('Non-reversible V1 collector')
    return result""")
Path('collector.py').write_text(Path('tmp/guard_prefix').read_text()+guard+'\n'+Path('tmp/guard_end').read_text()+body.rstrip()+'\n')
