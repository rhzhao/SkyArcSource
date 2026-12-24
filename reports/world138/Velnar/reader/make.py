"""Build the standalone offline reader and printable folio. Requires Pillow, reportlab and macOS fonts."""
import base64,html,io,json,os,re,sys
from pathlib import Path
from PIL import Image
from concurrent.futures import ThreadPoolExecutor

here=Path(__file__).resolve().parent
root=here.parent
scratch=Path(os.getenv('SKYARC_CACHE',str((root/'terrain' if (root/'terrain').exists() else root.parents[2]/'.local/north138')/'reader-cache')))
scratch.mkdir(parents=True,exist_ok=True)
stops=[0,300,600,900,1200,1250,1300,1350,1400,1450,1460,1470,1480,1490,1500]
def plain(s):
    return re.sub(r'\[([^]]+)\]\([^)]+\)',r'\1',s.replace('**','').replace('`','')).strip()
def paragraph(s):
    return re.sub(r'\*\*(.+?)\*\*',r'<strong>\1</strong>',html.escape(s.strip().removeprefix('- ')))
def parse():
    source=(root/'history.md').read_text()
    chunks=re.split(r'(?m)^## +(?=\d\d\b)',source)[1:]
    assert len(chunks)==14,len(chunks)
    walks=re.split(r'(?m)^## +',(root/'riverside.md').read_text())[1:]
    assert len(walks)==14
    years=[]
    for n,c in enumerate(chunks):
        header,body=c.split('\n',1)
        assert int(header[:2])==n+1,header
        a,b=stops[n]+1,stops[n+1]
        title=re.sub(r'[（(]?第?\s*\d+[年]?\s*[-~—–至]\s*\d+年?[）)]?','',plain(header[2:])).strip(' ：:|·—、.　-')
        parts=re.split(r'(?m)^### +',body.split('\n## ',1)[0])[1:]
        texts=[]
        for sub in parts[:2]:
            lines=sub.strip().splitlines()
            clean=[l.strip() for l in lines[1:] if l.strip() and not l.startswith(('!','---','[','>','## '))]
            texts.append(clean)
        assert len(texts)==2 and all(texts),(n,header,texts)
        label,body=walks[n].strip().split('\n',1)
        assert int(label[:2])==n*2+2
        walk=label.split('　')[-1]
        texts[1].extend(['**桥头漫步 · '+walk+'**',body.strip()])
        years.append(dict(title=title,**{'from':a,'to':b},story=[''.join('<p>'+paragraph(l)+'</p>' for l in ls) for ls in texts],texts=[[plain(l.lstrip('- ')) for l in ls] for ls in texts]))
    return years
def convert(pair):
    n,preset=pair
    path=root/'plates'/f'{n:02}.png'
    size,quality,fmt={'tiny':(960,75,'WEBP'),'full':(3000,90,'WEBP'),'pdf':(3600,92,'JPEG')}[preset]
    cache=scratch/f'{n:02}-{preset}.{fmt.lower()}'
    if not cache.exists() or cache.stat().st_mtime < path.stat().st_mtime:
        with Image.open(path) as orig:
            image=orig.convert('RGB')
            image.thumbnail((size,size),Image.Resampling.LANCZOS)
            image.save(cache,fmt,quality=quality,method=3,subsampling=0)
    return cache
def getimages(preset):
    with ThreadPoolExecutor(4) as ex:
        return list(ex.map(convert,[(i,preset) for i in range(1,29)]))
def reader(years,preset):
    tiny=preset=='tiny'
    tem=(here/'template.html').read_text()
    images=['data:image/webp;base64,'+base64.b64encode(p.read_bytes()).decode() for p in getimages(preset)]
    records=[dict(title=t['title'],story=t['story'],**{'from':t['from'],'to':t['to']}) for t in years]
    if tiny:
        plan=json.loads((root/'plan.json').read_text())
        for record,period in zip(records,plan['periods']):
            record['story']=['<p>'+html.escape(''.join(period[k+'_summary']))+'</p>' for k in ('regional','local')]
        tem=tem.replace('order.map(k=>','order.slice(0,1).map(k=>').replace('<h1>北境一千五百年</h1>','').replace('点图放大，拖动查看。换期保留视野。','点击放大，换期保留视野。')
    if not tiny:
        tem=tem.replace('<style>','<style>\nmain{padding:clamp(10px,2.2vw,32px)}body{background:#f7f9f6}').replace('</style>','@media(prefers-color-scheme:dark){body{color:#e6edef;background:#0d1920}main{--line:#3f5156}article h3,.kicker{color:#65cabb}}</style>')
    js=json.dumps(dict(images=images,years=records),ensure_ascii=False).replace('</','<\\/')
    dest=(scratch/'inline.html' if tiny else root/'index.html')
    dest.write_text(tem.replace('__ATLAS__',js))
    print(dest,dest.stat().st_size,flush=True)
def book(years):
    from reportlab.pdfgen import canvas
    from reportlab.lib.colors import HexColor
    from reportlab.pdfbase import pdfmetrics as font
    from reportlab.pdfbase.ttfonts import TTFont
    for name,file in [('Regular','Light'),('Bold','Medium')]:
        font.registerFont(TTFont(name,'/System/Library/Fonts/STHeiti '+file+'.ttc',subfontIndex=1))
    images=getimages('pdf')
    dest=root/'SkyArc-North.pdf'
    c=canvas.Canvas(str(dest),pagesize=(1264,904),pageCompression=1)
    c.setTitle('SkyArc  ·  北境一千五百年')
    c.setAuthor('SkyArc   /   Neon')
    ink='#112d3e';accent='#137673';paper='#f6f8f4';muted='#476477'
    def put(x,y,s,sz=16,col=ink,f='Regular',right=False):
        c.setFillColor(HexColor(col));c.setFont(f,sz)
        (c.drawRightString if right else c.drawString)(x,y,s)
    def block(x,y,w,h,color):
        c.setFillColor(HexColor(color));c.rect(x,y,w,h,fill=1,stroke=0)
    def wrap(lines,w,sz):
        res=[]
        for text in lines:
            s=''
            for word in re.findall(r"[a-zA-Z0-9_'.-]+|.",text):
                if s and font.stringWidth(s+word,'Regular',sz)>w and word not in '、，。！？）”》：；':
                    res.append(s);s=''
                s+=word
            if s:res.append(s)
            res.append('')
        return res
    def prose(x,y,w,h,ls,sz=17):
        while True:
            paragraphs=wrap(ls,w,sz)
            if sum((1.63 if l else .66)*sz for l in paragraphs)<h or sz<=9:break
            sz-=.25
        top=y
        for l in paragraphs:
            if l:put(x,y,l,sz)
            y-=sz*(1.63 if l else .66)
        assert top-y <= h+1,(ls,top-y,h)
    block(0,0,1264,904,ink)
    put(49,837,'S K Y A R C     /     N O R T H     ·     01 — 28',17,'#8ddaca','Helvetica-Bold')
    put(45,738,'北境一千五百年',54,paper,'Bold')
    for j,l in enumerate(['从一条河两岸的定居点出发，','追踪一座高纬度城市的街道、','港口和能源如何改变。']):
        put(48,660-j*36,l,22,'#dae8ea')
    for j,l in enumerate(['全境图看山谷、资源、农业与交通。','双数图沿河回到市中心和入海口。','点击右侧图号可直接跳转。']):
        put(49,400-j*30,l,17,'#9dd5ce')
    put(49,122,'据游戏地形独立推演的架空历史',16,'#dae8ea')
    put(49,91,'西侧大陆延伸到图外，机场只在末十年填海。',14,'#dae8ea')
    put(49,48,'NEON    /    SKYARC    ·    1500 YEARS',11,'#9dd5ce','Helvetica')
    put(526,837,'年代',16,'#8ddaca')
    put(685,837,'章节',16,'#8ddaca')
    put(1090,837,'全境',16,'#8ddaca')
    put(1168,837,'河口',16,'#8ddaca')
    for i,t in enumerate(years):
        y=784-i*54
        block(526,y+32,688,.65,'#45606a')
        put(526,y,f"{t['from']} – {t['to']}",16,paper,'Helvetica')
        put(685,y,t['title'],min(18,368/font.stringWidth(t['title'],'Bold',1)),paper,'Bold')
        for k in range(2):
            x=1090+k*78;n=i*2+k+1
            put(x,y,f'{n:02}',19,'#8ddaca','Helvetica-Bold')
            c.linkRect('',f'fig{n}',(x-6,y-7,x+50,y+29),relative=0,thickness=0)
    c.bookmarkPage('contents');c.addOutlineEntry('目录','contents',0)
    c.showPage()
    for i,t in enumerate(years):
        for k,name in enumerate(['全境','市中心与河口']):
            n=2*i+k+1
            c.bookmarkPage(f'fig{n}');c.addOutlineEntry(f"{n:02}　{t['title']} · {name}",f'fig{n}',0)
            block(0,0,1264,904,paper)
            put(30,859,'SKYARC    /    NORTH      +      '+str(t['from'])+' – '+str(t['to']),14,accent,'Helvetica-Bold')
            put(1228,859,'返回目录     /     '+str(n).zfill(2)+'     ·     28',14,muted,'Bold',True)
            c.linkRect('','contents',(1000,840,1240,890),thickness=0)
            block(30,838,1200,1,'#bacbc9')
            with Image.open(images[n-1]) as pic: ratio=pic.width/pic.height
            w=min(859,770*ratio);h=w/ratio
            x=w+60
            c.drawImage(str(images[n-1]),30,431-h/2,w,h)
            put(x,772,f'{n:02}     /     {name}',17,accent,'Bold')
            size=min(28,(1228-x)/font.stringWidth(t['title'],'Bold',1))
            put(x,718,t['title'],size,ink,'Bold')
            prose(x,661,1226-x,542,t['texts'][k],18)
            put(x,77,'查看同一时期的'+('全境图' if k else '河口图')+'   →',15,accent,'Bold')
            c.linkRect('',f'fig{n-1 if k else n+1}',(x,60,1228,103),thickness=0)
            c.showPage()
    c.save()
    print(dest,dest.stat().st_size,flush=True)
if __name__=='__main__':
    data=parse()
    for p in sys.argv[1:] or ['tiny','full','pdf']:
        if p=='pdf':book(data)
        else:reader(data,p)
