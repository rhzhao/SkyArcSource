import os,csv,base64,html
from pathlib import Path
from reportlab.pdfgen.canvas import Canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab import rl_config
import pypdfium2 as pdf
from PIL import Image
rl_config.useA85=0
d=Path(os.environ['D']);out=d/'Photos';out.mkdir(exist_ok=True)
pdfmetrics.registerFont(TTFont('CJK','/System/Library/Fonts/Supplemental/Arial Unicode.ttf'))
ids=[f'{i:02}' for i in range(1,57)]
sc={r['id']:r['scene'] for r in csv.DictReader(open(d/'data/poses.csv'))}
stages=['白天','黄昏','落日（188、159） / 暮光（192）','夜间']
views=dict(overview='全景',near='近景',middle='中景',far='远景')
book=out/'SkyArc-01-56.pdf'
c=Canvas(str(book),pagesize=(1100,664),pageCompression=1)
c.setTitle('SkyArc | 01-56 | iPhone Duo')
def draw(x,y,s,size,col='#172E3B',f='CJK'):
 c.setFont(f,size); c.setFillColor(col); c.drawString(x,y,s)
def link(x,y,w,h,dst):
 c.linkRect('',dst,(x,y,x+w,y+h),relative=0,thickness=0)
for i in ids:
 night=stages[(int(i)-1)//14];title=f'{i}　{sc[i]}　·　{night}'
 body=f"""<!doctype html><html lang=zh-CN><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>{title}</title><style>body{{max-width:1400px;margin:auto;padding:0 12px;background:#0f1920;color:white;font:15px/1.5 system-ui}}nav{{position:sticky;top:0;background:#0f1920;padding:12px 0}}a{{color:#89e2da;margin-right:18px}}img{{width:100%;display:block}}h1{{font-size:20px;margin-bottom:4px}}section{{scroll-margin-top:48px;padding-bottom:20px}}h2{{font-size:17px}}</style><h1>{title}</h1>上排原生，下排均衡。每排从左到右为 188、159、192。<nav>"""+''.join(f'<a href="#{k}">{v}</a>' for k,v in views.items())+'</nav>'
 for t,(k,v) in enumerate(views.items()):
  p=d/'compare'/k/(i+'.jpg')
  with Image.open(p) as im:w,h=im.size;im.verify()
  label=i+'-'+k
  c.bookmarkPage(label)
  c.addOutlineEntry(title if t==0 else v,label,level=int(t>0),closed=True)
  draw(22,619,i,26,'#006C68','Helvetica-Bold');draw(65,620,title[3:],20)
  for j,(a,b) in enumerate(views.items()):
   x=775+77*j
   c.setFillColor('#006C68' if a==k else '#E6F0F2');c.roundRect(x,610,68,32,6,fill=1,stroke=0)
   draw(x+19,620,b,15,'#FFFFFF' if a==k else '#1D4953');link(x,610,68,32,i+'-'+a)
  c.drawImage(str(p),22,39,1056,555,preserveAspectRatio=True,anchor='c')
  draw(22,15,'上排原生   /   下排均衡　　每排从左到右为 Build 188、159、192',13)
  for j,name in enumerate(ids):
   if name==i:continue
  if int(i)>1:draw(799,15,'上一组',13,'#006C68');link(790,4,61,29,f'{int(i)-1:02}-'+k)
  if int(i)<56:draw(869,15,'下一组',13,'#006C68');link(860,4,61,29,f'{int(i)+1:02}-'+k)
  draw(989,15,f'{c.getPageNumber():03}   /   224',13,'#466370','Helvetica-Bold')
  c.showPage()
  body+=f'<section id="{k}"><h2>{i}　{v}</h2><img alt="{i} {v}" src="data:image/jpeg;base64,{base64.b64encode(p.read_bytes()).decode()}"></section>'
 (out/(i+'.html')).write_text(body+'</html>')
c.save()
doc=pdf.PdfDocument(book);assert len(doc)==224
for n in range(224):
 page=doc[n]
 assert len(list(page.get_objects(filter=[pdf.raw.FPDF_PAGEOBJ_IMAGE])))==1
 pic=page.render(scale=.45 if n!=20 else .91).to_pil()
 assert max(pic.convert('L').crop((18,55,pic.width-18,pic.height-56)).getextrema())>18
 if n in [20,136,193]:pic.save(Path(os.environ['TMPDIR'])/f'proof-{n//4+1:02}.png')
print('PASS',book,book.stat().st_size,len(doc))
