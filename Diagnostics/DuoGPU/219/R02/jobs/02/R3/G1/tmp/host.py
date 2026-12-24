import verify,inspect
from pathlib import Path
f=inspect.getsource(verify.check_hosts).split('    pair=third(')[0]
f+="""
    for name,body in b.items():
        Path('tmp',name).write_text(body)
        subprocess.run([os.environ['FMT'],'--edition','2021','--config','skip_children=true','--emit','stdout'],
                input=body.encode(),stdout=subprocess.DEVNULL,check=True)
    print('anchors and parse',len(b))
check_hosts()
"""
exec(f,vars(verify))
