"""In-memory adapter. No loading external code, registering runtime arms or writing files."""
import hashlib
import re
import patch

PARENT = 'd5eb7ebd2b49170f8c9e80f64e75ec150ebcf6fa472c2d98ebddde6e3f8ab669'
_PACKAGE = '844f4640fe1f8c8aa91bfbfe6081225b98e3ccc662a2c36fd8e116057e1cd4b7'
_A = {
    'hardware': '20a0a8c643175b3644bca7d691c5c75bcd8a0a041e8ea80da849f91fe2e7f6d9',
    'daylight': '390d1659a8f578c7ccb524aaf35a5ff3ec726028457f7ba1777967c6130d124d',
    'clear_dusk': 'ddbc937ce4bf473ee8b5971ea0df4bdcb5b11adc4db4e1cc13719227d1892877',
    'nocturnal': '89ba634a6c14d253b61ef9b0f741c11b5828fc7e208fcf968ce16961d1956896',
    'night': '231dfbd80d4627b0b204a730088411a581a7ce90c60ddecf2734d841c0dd6ce6',
}
SLOTS = {
    'V1': ('source', 'dispatch'),
    'G1': ('source', 'reads'),
    'G3': ('source', 'lifetime'),
    'V2': ('sidecar', 'upload'),
    'G2': ('sidecar', 'counterexample'),
    'V3': ('sidecar', 'generation'),
}


def _require(ok, error):
    if not ok:
        raise ValueError(error)


def _digest(src):
    _require(isinstance(src, str), 'source must be UTF-8 text')
    return hashlib.sha256(src.encode()).hexdigest()


def pins(sources):
    _require(isinstance(sources, dict) and sources.keys() == _A.keys(), 'expected five exact library names')
    return {k:_digest(sources[k]) for k in _A}


def choose(bases, requests=(), expected=None):
    """Offline resolution of one request. Caller supplies a previously locked key digest set."""
    _require(pins(bases) == _A, 'no valid A, reject assembly')
    fallback = dict(bases)
    if type(requests) not in (tuple, list) or len(requests) > 1:
        return 'A', fallback, False, 'invalid or repeated request'
    key = requests[0] if requests else 'A'
    if key not in patch.KEYS:
        return 'A', fallback, False, 'unknown key'
    if key == 'A' and expected is None:
        return 'A', fallback, True, 'off'
    chosen = {lib:patch.select(src, key) for lib,src in bases.items()}
    if pins(chosen) != expected:
        return 'A', fallback, False, 'missing or incorrect lock'
    return key, chosen, True, 'source only'


def readback(bases, requests, expected, actual, observed):
    """Compare the returned source fingerprints, never infer an actual runtime or PSO."""
    key, _, valid, _ = choose(bases, requests, expected)
    if not valid or key != actual or observed != (_A if key == 'A' else expected):
        return False, 'invalid sample, request A'
    return True, 'source identity only'


def receive(slot, parent, inputs, outputs, receipt):
    """Validate a sealed, quarantined candidate. Returns metadata, no activation capability.

    The host provides exact text dictionaries and frozen manifest/evidence identifiers.
    A receipt records provenance claims; the author must review the actual evidence.
    """
    _require(slot in SLOTS and parent in ('A','FS','F'), 'unknown slot or input arm')
    kind, variable = SLOTS[slot]
    before, after = pins(inputs), pins(outputs)
    _require(isinstance(receipt, dict), 'missing receipt')
    required = dict(slot=slot, kind=kind, variable=variable, parent=parent,
                    parent_manifest_sha256=PARENT, reference_package_sha256=_PACKAGE,
                    inputs=before, outputs=after, state='sealed', default='A')
    _require(set(receipt) == set(required) | {'submission_sha256','evidence_sha256'}, 'receipt shape')
    for name,value in required.items():
        _require(receipt.get(name) == value, 'bad '+name)
    for name in ('submission_sha256','evidence_sha256'):
        value = receipt[name]
        _require(isinstance(value,str) and re.fullmatch('[0-9a-f]{64}',value)
                 and value != '0'*64, 'unsealed '+name)
    _require((after == before) == (kind == 'sidecar'), 'wrong lane or no source change')
    for lib,src in inputs.items():
        _require(before[lib] == REFERENCE[parent][lib], 'wrong reference for '+lib)
        if kind == 'source':
            candidate = outputs[lib]
            _require(candidate and candidate.count('// duo219 ') <= 1, 'empty or stacked source')
            _require(re.findall(r'\[\[[^]]+\]\]',src) == re.findall(r'\[\[[^]]+\]\]',candidate),
                     'changed bindings')
            for pred in ('bool at_night', 'bool no_direct_sun', 'bool period_has'):
                if '\n'+pred+'(\n' in src:
                    _require(patch._function(candidate,pred) == patch._function(src,pred),
                             'changed predicate')
    return {**required,'submission_sha256':receipt['submission_sha256'],
            'evidence_sha256':receipt['evidence_sha256'],'state':'pending_review','merge':False}



REFERENCE = {'A': _A,
    'FS': {
        'hardware': 'f6c37875103bc97e81e5528bc6e6ce967927fc2fd5559ccb203fcdf5ad2426b6',
        'daylight': '7ab76702dddc9dacf2d41ad5768e2f76ca90e5e633ba250b68277d03414c941a',
        'clear_dusk': '5a5789053a5f4871e38eb5249c1358c01fe5d81275417d2ea66e9c3350abd57e',
        'nocturnal': 'e43a971f29f8a4fb326932745b1884830737b3d78c469d7dad62303d68d4763a',
        'night': '13e6adecfcc6af3bfa14810bae2373dbdfb2182f88499708ecb6fea8e2fcf9e9',
    },
    'F': {
        'hardware': '761ddc9430bfc54c686267ec08c2d3546d291ebd7c34c0a34a989a57ceabca78',
        'daylight': 'd9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378',
        'clear_dusk': '01fbce1ec3ab591e1ca28dbb06c6e46411f6638687c8a4c2bae5d0ae5bff2fdc',
        'nocturnal': 'c0a675eabd0afd2493ab098552b57ca7dda7328387a92529e30f953131075ebb',
        'night': '968d560064f89653526574a6e6bf98d425830bbf649b28a72f9b94d797d1aca4',
    },
}
