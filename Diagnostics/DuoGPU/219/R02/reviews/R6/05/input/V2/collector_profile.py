"""Assemble exactly one offline fixed VS/VO collector for a known C03 revision.
Schema 2 alone cannot distinguish R5 and R6. No log, transport or device access.
"""
def assemble(flight, profile, owner, after_flush):
    if profile not in ('R5','R6') or owner not in ('I2','V1','V3'):
        raise ValueError('unrecognized collector profile')
    revision=int(profile[1])
    if owner in ('V1','V3'):
        text=after_flush(flight,c03=revision)
        if text.count(f'if ledger: opts.v3_c03_revision={revision}')!=1:
            raise ValueError('collector did not bind C03 revision')
        return text
    return bind_i2(after_flush(flight),profile)


def bind_i2(text, profile):
    """Allow only the selected exact shape, including empty R6 unexpected."""
    if profile not in ('R5','R6') or '# V2 pinned close profile' in text:
        raise ValueError('unsupported or duplicate close profile')
    if text.count('def ledger_receipt(')!=1 or text.count('state=ledger_json(line[')!=1:
        raise ValueError('expected one two-terminal collector')
    keys='schema valid lock registered expected missing duplicate late parts requested actual seal'
    strict=f"set(state)!=set('{keys}'.split())"
    if text.count('    if type(state) is not dict or '+strict+':\n')!=1:
        raise ValueError('unrecognized registration validator')
    if profile=='R6':
        predicate="("+strict.replace("missing duplicate","missing unexpected duplicate")+" or state['unexpected']!=[])"
        text=text.replace(strict,predicate,1)
    anchor='    ledger_artifacts(state,opts)\n    return state['
    if text.count(anchor)!=1:
        raise ValueError('unrecognized artifact gate')
    text=text.replace(anchor,'''    # V2 pinned close profile '''+profile+'''
    if state['expected']!=expected or [p['name'] for p in state['parts']]!=expected:
        raise RuntimeError('registration order mismatch')
'''+anchor)
    compile(text,'offline-collector','exec')
    return text
