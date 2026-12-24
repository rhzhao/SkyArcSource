"""Exercise the two frozen Notice implementations in isolation with identical input."""
from hashlib import sha256
from pathlib import Path
import subprocess
import tempfile
import patch
from selfcheck import HERE, BIN, check

DRIVER = '''
fn main() {
    let n = Notice::default();
    let mut forced = 0usize;
    for _ in 0..400 {
        if n.request() {
            forced += 1;
            let epoch = n.begin().unwrap();
            assert!(!Notice::presented(&n.state,epoch,0.0));
            assert!(!Notice::presented(&n.state,epoch,0.0));
            assert!(!Notice::presented(&n.state,epoch,1.0));
        }
    }
    println!("{forced}");
}
'''


def extract(p):
    src=p.read_text()
    a=src.index('#[derive(Default)]\npub(super) struct Notice')
    b=src.index('    pub(super) fn attach(',a)
    return src[a:b]


def verify():
    root=Path(tempfile.mkdtemp(dir=HERE/'tmp',prefix='R6-menu-'))
    for rev,folder,expected in [('R5',patch.D/'reviews/R5/01/input/I1',25),('R6',HERE,3)]:
        impl=extract(folder/'meter.rs')
        check(impl==extract(folder/'lean/full'/patch.APPLE/'meter.rs'),'lean/default menu mismatch')
        code='mod cpu { use std::sync::{Arc,atomic::{AtomicU64,Ordering}};\n'+impl+'}\n'
        code+=DRIVER.replace('fn main()', 'pub fn test()')+'}\nfn main(){cpu::test()}'
        binary=root/rev
        subprocess.run([BIN/'rustc','--edition','2021','-A','dead_code','-','-o',binary],
                       input=code.encode(),check=True)
        result=subprocess.run([binary],check=True,text=True,capture_output=True)
        check(int(result.stdout)==expected,'wrong attempt count')
        check(result.stderr.splitlines()==(['Duo meter menu unconfirmed attempts=3 worker=false']
              if rev=='R6' else []),'unexpected menu outcome')
        print(rev,'400 simulated ticks, invalid presentation each draw, requested',expected,
              'terminal failure lines',len(result.stderr.splitlines()),
              'same default/lean Notice sha256',sha256(impl.encode()).hexdigest())


if __name__=='__main__':
    verify()
