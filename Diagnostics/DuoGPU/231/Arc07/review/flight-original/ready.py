"""Read-only preflight. Do not create take directory before checking cooldown."""
from collect import *
def ready(with_display=True):
    require(not (P/'STOP').exists() and not (P/'device/CRITICAL').exists(),'stopped')
    for l in (P/'snapshots/b231/adjacent.sha256').read_text().splitlines():
        h,f=l.split('  ');require(sha(Path(f))==h,'source conflict '+f)
    a=sorted((P/'device').glob('start-*.json'))
    require(len(a)<20,'at launch limit')
    if a:
        prior=P/'runs'/load(a[-1])['name']
        epoch=load(prior/'ended.json')['epoch']+180
        print('prior end +180',datetime.datetime.fromtimestamp(epoch).isoformat(),f'left {epoch-time.time():.1f}')
        if time.time()<epoch: return False
    if with_display:
        dev=host()['select_device'](tool('list','devices')['devices'])
        require(digest((''.join(dev)).encode())==load(BEFORE)['duo'],'pin')
        assert phone.display_id(dev[0])
        print(now(),'Duo display OK')
    return True
if __name__=='__main__':sys.exit(0 if ready('--time' not in sys.argv) else 3)
