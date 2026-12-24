"""F1 R2 F -> optional G1_LATE_BLOCK. No file access and no implicit enablement."""
from hashlib import sha256

PARENT = 'd5eb7ebd2b49170f8c9e80f64e75ec150ebcf6fa472c2d98ebddde6e3f8ab669'
PACKAGE = '844f4640fe1f8c8aa91bfbfe6081225b98e3ccc662a2c36fd8e116057e1cd4b7'
F = {
    'hardware': '761ddc9430bfc54c686267ec08c2d3546d291ebd7c34c0a34a989a57ceabca78',
    'daylight': 'd9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378',
    'clear_dusk': '01fbce1ec3ab591e1ca28dbb06c6e46411f6638687c8a4c2bae5d0ae5bff2fdc',
    'nocturnal': 'c0a675eabd0afd2493ab098552b57ca7dda7328387a92529e30f953131075ebb',
    'night': '968d560064f89653526574a6e6bf98d425830bbf649b28a72f9b94d797d1aca4',
}
_DEFINITION = 'metal::float3 street_contact(\n'
_ENTRY = 'inline F1Surface f1_forward(\n'
_NAME = 'g1_f1_street_contact'
_CALL = 'metal::float3 _e2549 = street_contact(p_72, dist_16, blocks, _buffer_sizes);'
_BASE = '            metal::float4 b_7 = blocks[index_3];\n'
_FILTER = '''            float _e61 = blocks[index_3 + 2u].w;
            if (_e61 < 0.0) {
                continue;
            }
'''
_SIZE = '            metal::float4 halfSize = blocks[index_3 + 1u];\n'


def _require(ok, msg):
    if not ok:
        raise ValueError('G1_LATE_BLOCK: ' + msg)


def _function(src, declaration):
    _require(src.count('\n'+declaration)==1, 'missing or duplicate declaration')
    start = src.index('\n'+declaration)+1
    end = src.index('\n}\n',start)+2
    text = src[start:end]
    _require(text.count('{')==text.count('}'), 'malformed function')
    return text


def _replace(src, old, new):
    _require(src.count(old)==1, 'anchor drift')
    return src.replace(old,new,1)


def _pin(src):
    _require(sha256(src.encode('utf-8')).hexdigest() in F.values(), 'need pristine F1 R2 on')


def transform(src: str, mode='off') -> str:
    if mode == 'off':
        return src
    _require(mode in ('split','on'), 'unknown mode')
    _pin(src)
    _require(_NAME not in src, 'duplicate apply')
    original = _function(src,_DEFINITION)
    private = _replace(original,'street_contact(',_NAME+'(')
    _require(private.count(_BASE+_FILTER+_SIZE)==1, 'record layout')
    if mode == 'on':
        private = _replace(private,_BASE+_FILTER+_SIZE,_FILTER+_BASE+_SIZE)
    forward = _function(src,_ENTRY)
    forward2 = _replace(forward,_CALL,_CALL.replace('street_contact',_NAME))
    return _replace(src,forward,private+'\n\n'+forward2)


def restore(src: str) -> str:
    """Inverse requires a pristine F or exactly regenerated derivative of that F."""
    if _NAME not in src:
        _pin(src)
        return src
    helper = _function(src,'metal::float3 '+_NAME+'(\n')
    candidate = _replace(src,helper+'\n\n'+_ENTRY,_ENTRY)
    candidate = _replace(candidate,_CALL.replace('street_contact',_NAME),_CALL)
    _pin(candidate)
    _require(any(transform(candidate,m)==src for m in ('split','on')), 'modified private helper')
    return candidate
