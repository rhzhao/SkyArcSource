"""Exercise public clone API in memory, with and without an environment batch."""
import os
from pathlib import Path
import sys
import patch
from verify import check,reject,HERE


def check_clone(batch,root):
    batch=Path(batch).resolve(strict=True)
    originals=patch.frozen(batch/'baseline/A1')
    reject(lambda: patch.apply(batch/'baseline/src218',batch_dir=batch))
    reject(lambda: patch.apply(root,arm='winner'))
    reject(lambda: patch.apply(root,mode='deferred'))
    for arm in patch.ARMS:
        for mode in ('off','split','on'):
            options={} if mode=='on' else dict(batch_dir=batch, baseline_dir=batch/'baseline/A1')
            output=patch.apply(root,mode=mode,arm=arm,**options)
            check(set(output)=={lib+'.metal' for lib in patch.LIBS},'wrong returned libraries')
            for name,text in output.items():
                expected=(originals[name[:-6]].encode() if mode=='off' else
                          (HERE/'evidence'/(arm+'-'+mode)/name).read_bytes())
                check(text.encode()==expected,arm+' '+mode+' '+name)
        print(arm,'off/split explicit batch, on inferred batch, five libraries match')
    print('Rejected non-clone, removed winner and invalid mode. No work tree output.')


if __name__=='__main__':
    os.environ.pop('D',None)
    check_clone(*sys.argv[1:])
