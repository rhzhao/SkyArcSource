"""Local CSS evidence viewer. Source pixels are read directly from original PNGs."""
import csv,os,subprocess,pathlib,sys
base=pathlib.Path(__file__).resolve().parent
os.chdir(base)
profile=base/'local-browser'
profile.mkdir(exist_ok=True)
for name in ['tmp','home','cache','profile']:(profile/name).mkdir(exist_ok=True)
env=dict(os.environ,HOME=str(profile/'home'),TMPDIR=str(profile/'tmp'),XDG_CACHE_HOME=str(profile/'cache'))
rows={int(r['id']):r for r in csv.DictReader(open("measure.csv"))}
def show(ids,focus=False):
    html="""<!doctype html><html><meta charset=utf-8><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src file:"><title>G2</title><style>*{padding:0;margin:0;box-sizing:border-box}html,body{background:#222;color:#fff;font:14px monospace}header{height:23px;line-height:23px}section{display:flex}article{position:relative;overflow:hidden}article img{position:absolute;image-rendering:pixelated}</style>"""
    W,H=(824,580) if focus else (292,205)
    U,H1=(356,580) if focus else (256,205)
    width=2*(W+U+6)
    height=len(ids)*(H+31)
    label=f"{ids[0]}-{ids[-1]}-LR"+("-detail" if focus else "")
    for i in ids:
        r=rows[i];w,h=int(r['width']),int(r['height'])
        x,y=map(int,r['peak_xy'].split(',')) if r['peak_xy'] else (w//2,h//2)
        z=2 if focus else (5 if w>200 else 2)
        dx=max(min(U//2-x*z,0),U-w*z);dy=max(min(H1//2-y*z,0),H1-h*z)
        html+='<section>'
        for s in 'LR':
            src='../../'+r[s+'_path']
            desc=f"{i}-{s}  |  RGB {r['rgb_px']}  max {r['peak']}  |  ({x},{y}) {r['peak_rgb_'+s]}  {z}x"
            html+=f'<div style="width:{W+U+6}px;height:{H+31}px"><header>{desc}</header><section><img src="{src}" style="width:{W}px;height:{H}px;object-fit:contain"><article style="width:{U}px;height:{H1}px"><img src="{src}" style="width:{w*z}px;left:{dx}px;top:{dy}px"></article></section></div>'
        html+='</section>'
    f=base/(label+'.html')
    f.write_text(html+'</html>')
    args=['/Applications/Google Chrome.app/Contents/MacOS/Google Chrome','--headless','--disable-gpu','--disable-software-rasterizer','--disable-gpu-compositing','--no-first-run','--no-default-browser-check','--disable-breakpad','--disable-crash-reporter','--disable-component-update','--disable-background-networking','--disable-sync','--disable-extensions','--disable-default-apps','--disable-features=MediaRouter,OptimizationHints','--host-resolver-rules=MAP * ~NOTFOUND','--proxy-server=http://127.0.0.1:1','--hide-scrollbars',f'--user-data-dir={profile}/profile',f'--disk-cache-dir={profile}/cache',f'--window-size={width},{height}',f'--screenshot={base}/{label}.png',f.as_uri()]
    result=subprocess.Popen(args,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    from PIL import Image
    import time
    path=base/(label+'.png')
    for count in range(120):
        if result.poll() is not None:break
        if path.exists() and path.stat().st_mtime>f.stat().st_mtime:
            try:
                with Image.open(path) as screen: screen.verify()
                break
            except Exception:pass
        time.sleep(0.1)
    try:result.wait(timeout=0.5)
    except subprocess.TimeoutExpired:
        result.terminate()
        try:result.wait(timeout=0.4)
        except subprocess.TimeoutExpired:result.kill();result.wait()
    with Image.open(path) as screen:screen.verify()
    if path.stat().st_mtime < f.stat().st_mtime:raise RuntimeError(result.returncode)
    print(label,(base/(label+'.png')).stat().st_size,flush=True)
for n in sys.argv[1:]:
    if n.startswith('d'):show([int(n[1:])],True)
    else:show(list(range(int(n),min(int(n)+7,404))))
