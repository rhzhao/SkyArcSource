from build import *
years=split_history(ROOT/'neon'/'history.md')
with ThreadPoolExecutor(3) as pool:rows=list(pool.map(row,range(28),years))
for kind in ['inline','full']:
    template=(HERE/'atlas.html').read_text()
    records=[]
    for r in rows:
        src='data:image/webp;base64,'+base64.b64encode((CACHE/(r['sha']+kind)).read_bytes()).decode()
        records.append(dict(id=r['id'],title=r['title'],body=''.join('<p>'+html.escape(line)+'</p>' for line in r['lines']),src=src))
    atlas=dict(labels=LABELS,phases=PHASES,periods=PERIODS,maps=records)
    template=re.sub(r'<select id="mode".*?</select>','<input type="hidden" id="mode" value="0">',template)
    template=template.replace('56 幅图','28 幅图').replace('架空历史双案','Neon 推演').replace('两份推演采用同一地形和河道，','').replace("let period=0,scope=0","let period=0,scope=0")
    template=template.replace('两版河口图取景范围不同，请按各图比例尺比较。','')
    if kind=='full':
        template=template.replace('/*local*/','body{background:#f6f6f0}main{padding:clamp(12px,3vw,40px)}')
        path=ROOT/'neon'/'Neon-01-28.html'
    else:
        template=re.sub('<header>.*?</header>','',template)
        template=template.replace('/*local*/','section p{font-size:14px}section{max-height:210px;overflow:auto}')
        path=CACHE/'neon.html'
    path.write_text(template.replace('__DATA__',json.dumps(atlas,ensure_ascii=False,separators=(',',':')).replace('</','<\\/')))
    print(path,path.stat().st_size)
with zipfile.ZipFile(ROOT/'neon'/'Neon-01-28.zip','w',zipfile.ZIP_DEFLATED) as z:
 for r in rows:z.write(ROOT/r['file'],str(Path(r['file']).relative_to('neon')),compress_type=zipfile.ZIP_STORED)
 for f in ['history.md','plan.json','Neon-01-28.html']:z.write(ROOT/'neon'/f,f)
with zipfile.ZipFile(ROOT/'neon'/'Neon-01-28.zip') as z:
 assert z.testzip() is None
 for r in rows:assert hashlib.sha256(z.read('plates/'+r['id']+'.png')).hexdigest()==r['sha']
print('OK')
