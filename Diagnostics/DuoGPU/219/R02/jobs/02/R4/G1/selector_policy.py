"""Offline GP selector identity. Never modify production routing or trust a receipt alone."""
from hashlib import sha256

FROZEN = 'ce8e0ad850fd9a6173390446e76c0a24c3f1f155e93066e0060ea7a15475da0e'
# Exact audited Rust function texts. Only FROZEN is the default. Other digests
# differ solely in one/both quality guards, and require a separate source pin.
QUALITY = {
    FROZEN: ((1,), (1,)),
    '4de071c58d2ccf6df43a71907381ced6bb86fe967f22472727fd965574345970': ((1,2), (1,)),
    '6d3583c23f162d1599ff1faa69590a7b43ceef8d9d3df90b810942e28a13cc7e': ((1,), (1,2)),
    '08cbfd3c97fe30132e8fe749996cbbc1e7a1cf593c89efe15b070303db67ee2e': ((1,2), (1,2)),
}


def digest(scene):
    bodies=[]
    for name in ('use_daylight','use_clear_dusk','use_night_town'):
        token='fn '+name+'('
        if scene.count(token)!=1:
            raise ValueError('missing or duplicate GP selector '+name)
        start=scene.index(token)
        bodies.append(scene[start:scene.index('\n}',start)+2])
    key=sha256('\n'.join(bodies).encode()).hexdigest()
    if key not in QUALITY:
        raise ValueError('unreviewed GP selector code')
    return key


def expected(key, quality, period, full):
    if (type(key) is not str or key not in QUALITY or type(quality) is not int or quality not in (1,2)
            or type(period) is not int or period not in range(4) or type(full) is not bool):
        raise ValueError('unknown GP selector, quality, time or night state')
    day_q,night_q=QUALITY[key]
    day=quality in day_q and period in (0,1)
    night=quality in night_q and period==3
    return [day,day and period==1,night and full,night and not full]
