"""Build the offline comparison, map manifest and print atlas. Python 3.9+, Pillow, reportlab, pypdf."""
import json, re, io, html, base64, os, hashlib, zipfile
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from PIL import Image
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
CACHE=Path(os.environ.get("ATLAS_CACHE",str(ROOT.parents[1]/".local/r143/cache")))

NAMES=['Neon','Opus 5.5']
VIEWS=['全境','河口与主城']
DIRS=['neon','opus']
PERIODS=[1500,1200,900,600,300,250,200,150,100,50,40,30,20,10]
LABELS=[f'{a}–{b} 年前' for a,b in zip(PERIODS,PERIODS[1:])]+['10 年前至今']
PHASES=['两岸定居 · 冬季通道、耕地与洪水风险决定聚落能长到哪里。','城市扩张 · 观察港口、工业和住宅如何沿新干线向外生长。','中心加密 · 对照百年前的主干道，辨认码头、站前和桥头的填建。','街区更新 · 查找拆除的路段、保留的老街和重新开放的水岸。']
def clean(s):
    return re.sub(r'\[([^\]]+)\]\([^)]*\)',r'\1',s.replace('**','').replace('`','')).strip()
def split_history(path):
    data=path.read_text()
    parts=re.split(r'(?m)^##\s+(?=\d\d)',data)[1:]
    assert len(parts)==14,(path,len(parts))
    entries=[]
    for i,chunk in enumerate(parts):
        head,body=chunk.split('\n',1)
        assert int(head[:2])==i+1,head
        head=re.sub(r'（图\s*\d+\s*/\s*图\s*\d+）','',head)
        title=re.sub(r'\d+\s*(?:年前)?\s*[～~—–至到-]\s*(?:\d+\s*年前|现在|今|今天)', '',clean(head[2:])).strip(' ：:|·—、.　-（）()')
        sections=re.split(r'(?m)^###\s+',body.split('\n## ',1)[0])[1:]
        assert len(sections)>=2,(path,i)
        assert '全境' in sections[0].splitlines()[0],(path,sections[0][:30])
        for j,section in enumerate(sections[:2]):
            lines=[clean(line.lstrip('- ')) for line in section.splitlines()[1:] if line.strip() and not line.strip().startswith(('![','---','[','>','## '))]
            lines=[' · '.join(item.strip() for item in line.strip('|').split('|')) if line.startswith('|') else line for line in lines if not re.fullmatch(r'[| :–-]+',line)]
            assert lines,(path,i,j)
            entries.append(dict(title=title,lines=lines))
    return entries
def row(n,entry):
    a=n//28;i=n%28//2;k=n%2;num=f'{n+1:02}'
    path=ROOT/DIRS[a]/'plates'/(num+'.png')
    raw=path.read_bytes()
    sha=hashlib.sha256(raw).hexdigest()
    im=Image.open(io.BytesIO(raw)).convert('RGB')
    assert min(im.size)>=900,(path,im.size)
    for kind,width,quality,fmt in [('inline',840,75,'WEBP'),('book',2400,91,'JPEG'),('full',3000,90,'WEBP')]:
        f=CACHE/(sha+kind)
        if not f.exists():
            pic=im.copy();pic.thumbnail((width,width),Image.Resampling.LANCZOS)
            pic.save(f,format=fmt,quality=quality,method=2,subsampling=0)
    return dict(id=num,author=NAMES[a],era=LABELS[i],scale=VIEWS[k],file=str(path.relative_to(ROOT)),size=im.size,sha=sha,**entry)
def web(rows,kind):
    template=(HERE/'atlas.html').read_text()
    records=[]
    for r in rows:
        src='data:image/webp;base64,'+base64.b64encode((CACHE/(r['sha']+kind)).read_bytes()).decode()
        body=''.join('<p>'+html.escape(line)+'</p>' for line in r['lines'])
        records.append(dict(id=r['id'],title=r['title'],body=body,src=src))
    atlas=dict(labels=LABELS,phases=PHASES,periods=PERIODS,maps=records)
    if kind=='full':
        template=template.replace('/*local*/','body{background:#f6f6f0}main{padding:clamp(12px,3vw,40px)}@media(prefers-color-scheme:dark){body,dialog{color:#e1e9e6;background:#102129}main{--line:#39505b;--deep:#196762}}')
        path=ROOT/'index.html'
    else:
        template=re.sub('<header>.*?</header>','',template)
        template=template.replace('/*local*/','section p{font-size:14px}section{max-height:240px;overflow:auto}')
        path=CACHE/'inline.html'
    path.write_text(template.replace('__DATA__',json.dumps(atlas,ensure_ascii=False,separators=(',',':')).replace('</','<\\/')))
    print(path,path.stat().st_size)
def book(rows):
    from reportlab.pdfgen import canvas
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.lib.colors import HexColor
    from pypdf import PdfReader
    for name,face in [('R','Light'),('B','Medium')]:
        pdfmetrics.registerFont(TTFont(name,'/System/Library/Fonts/STHeiti '+face+'.ttc',subfontIndex=1))
    path=ROOT/'Velnar-01-56.pdf'
    W,H=1440,930
    c=canvas.Canvas(str(path),pagesize=(W,H),pageCompression=1)
    c.setTitle('韦尔纳 · 河口城市的 1500 年');c.setAuthor('SkyArc  /  Neon  +  Opus 5.5')
    ink='#193441';teal='#0D7066';muted='#45606D';light='#BAE8DB'
    def txt(x,y,text,size=16,color=ink,face='R'):
        c.setFillColor(HexColor(color));c.setFont(face,size);c.drawString(x,y,text)
    def rect(x,y,w,h,color):
        c.setFillColor(HexColor(color));c.rect(x,y,w,h,fill=1,stroke=0)
    def link(name,x,y,w,h):
        c.linkRect('',name,(x,y,x+w,y+h),relative=0,thickness=0)
    def wrap(line,font,size,width):
        out=[];cur='';length=0
        for ch in line:
            dx=pdfmetrics.stringWidth(ch,font,size)
            if length+dx>width and ch not in '。，、）！？；」》':
                out.append(cur);cur='';length=0
            cur+=ch;length+=dx
        if cur:out.append(cur)
        return out
    c.bookmarkPage('index');c.addOutlineEntry('目录','index',0)
    rect(0,0,W,H,ink)
    txt(59,852,'VELNAR     /     SKYARC                                        01 — 56',16,light,'Helvetica-Bold')
    txt(56,778,'河口城市的 1500 年',48,'#FFFFFF','B')
    txt(60,735,'同一片高纬大陆，两种独立推演。点击图号查看全境或城区，在图页下方切换同一时期的另一版。',18,light)
    for j,label in enumerate(['时间','阶段','Neon  ·  全境','河口与主城','Opus 5.5  ·  全境','河口与主城']):
        txt([60,308,685,856,1048,1250][j],672,label,17,light,'B')
    for i,year in enumerate(LABELS):
        y=628-i*42
        rect(60,y+27,1318,.7,'#355461')
        txt(60,y,year,18,'#ffffff','B');txt(308,y,PHASES[0 if i<4 else 1 if i<9 else 2 if i<12 else 3].split(' · ')[0],17,light)
        for j,x in enumerate([685,856,1048,1250]):
            idx=2*i+1+(j//2)*28+j%2
            txt(x,y,str(idx).zfill(2),20,light,'Helvetica-Bold');link(str(idx),x-6,y-9,110,36)
    txt(60,35,'西侧陆地延伸到图外。前 13 期机场位置为水下暗滩，仅最近 10 年出现人工岛。',15,light)
    c.showPage()
    sizes=[]
    for i,r in enumerate(rows):
        n=i+1;src=CACHE/(r['sha']+'book')
        rect(0,0,W,H,'#f9f9f4')
        c.bookmarkPage(str(n));c.addOutlineEntry(r['id']+'  '+r['author']+'   /   '+r['era']+'   '+r['scale'],str(n),0)
        txt(34,874,r['id']+'     /     '+r['author']+'      ·      '+r['scale'],22,teal,'B')
        txt(985,874,r['era'],22,ink,'B')
        txt(1304,874,'返回目录',17,muted,'B');link('index',1290,858,115,40)
        rect(34,849,1372,1,'#A3B8BA')
        ratio=r['size'][0]/r['size'][1];w=min(923,775*ratio);h=w/ratio
        c.drawImage(str(src),34+(923-w)/2,442-h/2,w,h)
        x=985;bw=412
        headline=wrap(r['title'],'B',25,bw)
        for j,line in enumerate(headline):txt(x,797-34*j,line,25,ink,'B')
        top=797-34*len(headline)-13
        for size in range(19,8,-1):
            paras=[wrap(s,'R',size,bw) for s in r['lines']]
            if sum(len(p)*size*1.48+9 for p in paras)<top-91:break
        y=top;sizes.append(size)
        for p in paras:
            for line in p:
                txt(x,y,line,size,ink);y-=size*1.48
            y-=9
        assert y>=80,(n,y,size)
        for k,other in enumerate([i^1,(i+28)%56]):
            xx=985+214*k
            label=rows[other]['scale'] if not k else rows[other]['author']
            txt(xx,50,'→  '+rows[other]['id']+'    '+label,16,teal,'B')
            link(str(other+1),xx-4,37,206,48)
        c.showPage()
    c.save()
    doc=PdfReader(path)
    assert len(doc.pages)==57 and len(doc.pages[0]['/Annots'])==56
    assert all(len(p['/Annots'])==3 for p in doc.pages[1:])
    print(path,'verified pages',len(doc.pages),'smallest text',min(sizes))
def main():
    CACHE.mkdir(parents=True,exist_ok=True)
    entries=[e for agent in DIRS for e in split_history(ROOT/agent/'history.md')]
    with ThreadPoolExecutor(3) as pool:rows=list(pool.map(row,range(56),entries))
    assert len(set(r['sha'] for r in rows))==56
    (ROOT/'manifest.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2))
    for k in ('inline','full'):web(rows,k)
    book(rows)
    with zipfile.ZipFile(ROOT/'Velnar-01-56.zip','w',zipfile.ZIP_DEFLATED,compresslevel=4) as z:
        for r in rows:z.write(ROOT/r['file'],r['file'],compress_type=zipfile.ZIP_STORED)
        for agent in DIRS:
            for f in sorted((ROOT/agent).iterdir()):
                if f.suffix in ('.py','.json','.md','.csv','.txt'):z.write(f,f.relative_to(ROOT))
        for f in [ROOT/'manifest.json',ROOT/'index.html',ROOT/'Velnar-01-56.pdf',*sorted((ROOT/'base').glob('*')),*sorted(HERE.glob('*'))]:
            if f.is_file():z.write(f,f.relative_to(ROOT))
    print('Done')
if __name__=='__main__':main()
