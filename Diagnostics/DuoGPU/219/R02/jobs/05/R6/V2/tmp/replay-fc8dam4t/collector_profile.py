"""Offline transform on *one* assembled I2, V1 or V3 collector.
Both registry shapes use schema 2. Bind the shape at assembly, never guess it
from input. No transport, device, file-writing or acceptance path here."""

def bind(text, profile):
    if profile not in ('R5','R6') or '# V2 pinned close profile' in text:
        raise ValueError('unsupported or duplicate close profile')
    if text.count('def ledger_receipt(')!=1 or text.count('state=ledger_json(line[')!=1:
        raise ValueError('expected one two-terminal collector')
    keys='schema valid lock registered expected missing duplicate late parts requested actual seal'
    strict=f"set(state)!=set('{keys}'.split())"
    bundled=strict.replace('set(state)',"(set(state)-{'unexpected'})")+" or state.get('unexpected',[])!=[]"
    variants=[strict,bundled,
              'state.get("unexpected",[])!=[] or '+strict.replace('set(state)','set(state)-{"unexpected"}')]
    match=[v for v in variants if text.count('    if type(state) is not dict or '+v+':\n')==1]
    if len(match)!=1 or text.count(match[0])!=1:
        raise ValueError('unrecognized registration validator')
    predicate=strict if profile=='R5' else "("+strict.replace("missing duplicate","missing unexpected duplicate")+" or state['unexpected']!=[])"
    text=text.replace(match[0],predicate)
    anchor='    ledger_artifacts(state,opts)\n    return state['
    if text.count(anchor)!=1:
        raise ValueError('unrecognized artifact gate')
    # I2 verifies sets. Also bind the observed registration order, even if
    # two successful records were transposed with unchanged cardinality.
    text=text.replace(anchor,'''    # V2 pinned close profile '''+profile+'''
    if state['expected']!=expected or [p['name'] for p in state['parts']]!=expected:
        raise RuntimeError('registration order mismatch')
'''+anchor)
    compile(text,'offline-collector','exec')
    return text
