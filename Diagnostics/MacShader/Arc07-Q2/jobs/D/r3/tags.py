"""Strict host settings for the unchanged D/r2 shaders. Same call shape as extra.config, plus `read`.
DR ray only   DN noise only   DB both   DR0 DN0 DB0 matching null control   DW magenta witness

config(tag, period, binary, read=None)
  period  the int 0 (daylight) or 1 (clear dusk). True, -1, 0.0 and '0' are refused
  binary  a key of PROGRAMS whose file still has the recorded digest
  read    whether the run reads images back: 0, 1, False, True, or None for "not stated".
          DW needs 1. It also returns SKYARC_READ=1, so a run that was started as timing by
          mistake reads images and fails the driver's own role check instead of giving a time
Every refusal is a ValueError that starts with tag, period, program, read or digest.
Not covered: page routing (the r2 suffix g is gone), evening glow, night, x* programs."""
import hashlib
from pathlib import Path
M = Path(__file__).resolve().parents[3]; R2 = M / 'jobs/D/r2'; ARCHIVE = M / 'archive'
LIBS = ('daylight', 'clear_dusk')
DIR = {'DR': 'ray/', 'DN': 'noise/', 'DB': '', 'DR0': 'null/ray/', 'DN0': 'null/noise/', 'DB0': 'null/both/', 'DW': 'witness/'}
# To admit another native build: pass the r2 gates on it first, then add its name and digest here.
PROGRAMS = {'native03': '2e54142500a8d6f41b58e5fcf3888a7ba741d6a71ecfda6753b73e609fb1b61d'}
PINS = {
    'ray/daylight.metal': 'fa54e96d2299b7818dade995142dcda8e8f7ef45afa36fa959c5fe390dfc4405',
    'ray/clear_dusk.metal': 'a286b52b86ba2bf02b77b33e29f7340be16fd3573bd16f994b7e0e9302456524',
    'noise/daylight.metal': 'ded34b4f2be18cc5d7cafa02ea6c43449e45b3ce513122508eba50b0a92c2480',
    'noise/clear_dusk.metal': '3ce6a2020f3694128e61c8018c3402f94de601c8e4836d50e0d98a26c74675ff',
    'daylight.metal': '50841426b0b78077d39942af8f65293941c6570e0af8a5622bdac1c3dcca00ad',
    'clear_dusk.metal': '0eb2da6db486a4aba711fa07758fd3c70d8c8d64ccd771006b1527b3a07ebde3',
    'null/ray/daylight.metal': 'c923018f27dce3d6ca33bc983323d9c53a204789fe37e45449439c4ab9cf8d5e',
    'null/ray/clear_dusk.metal': '477e486732e8dbefff6863d94fb481305791e8e38810c6d850504b152671ba93',
    'null/noise/daylight.metal': 'c48a0c8bef9648bb0b8b779b564cda0a14037346547374936b08e95afd4fa993',
    'null/noise/clear_dusk.metal': 'eafd4ca31e68b15847d0cec5a291e582faa0b1244cb31488cf6ef5c9df53362d',
    'null/both/daylight.metal': 'e9f6f3f534e01ff59fe5434272167860150d765ec5c1d685b9e4ed4aa6ca7b5f',
    'null/both/clear_dusk.metal': '4bfcbe474918b41698ee09a405c50f1cf99fa6181e458a960af44ebcf85c6a73',
    'witness/daylight.metal': '297c043fe6abf522b1e6796739935e498202293856e3f9d449dae81978048353',
    'witness/clear_dusk.metal': 'a15730bfe4693bdf1ac4cebbc39e0d9db7f4a1634b87e8bfa9bece5dcfd9d678',
}

def pinned(path, digest):
    try: got = hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError as e: raise ValueError(f'digest: cannot read {path}') from e
    if got != digest: raise ValueError(f'digest: {path} is {got}, expected {digest}')
def config(tag, period, binary, read=None):
    if type(tag) is not str or tag not in DIR: raise ValueError(f'tag {tag!r}: not a D arm')
    if type(period) is not int or period not in (0, 1): raise ValueError(f'period {period!r}: only the integers 0 and 1')
    if type(binary) is not str or binary not in PROGRAMS: raise ValueError(f'program {binary!r}: not admitted')
    if read is not None and (type(read) not in (int, bool) or read not in (0, 1)): raise ValueError(f'read {read!r}: only 0 or 1')
    if tag == 'DW' and not read: raise ValueError('read: DW is for image runs only, state read=1')
    rel = DIR[tag] + LIBS[period] + '.metal'; path = R2 / rel
    pinned(path, PINS[rel]); pinned(ARCHIVE / binary, PROGRAMS[binary])
    out = dict(SKYARC_LAB_GATE='P1B', SKYARC_CONTROL='ALT', MAC_SOURCE=str(path), MAC_DIGEST=PINS[rel], MAC_ENTRY='facade_fs',
               MAC_FUNC='none', MAC_RULE='set', MAC_ALLOW=f'{(1 << 128) - 1:x}', MAC_ANY='0')
    if tag == 'DW': out['SKYARC_READ'] = '1'
    return out
