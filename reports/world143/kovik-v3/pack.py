from pathlib import Path
import json,io,base64
from PIL import Image
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.utils import ImageReader
from pypdf import PdfReader
root=Path(__file__).resolve().parent
imgs=[root/f'{n:02}.png' for n in [1,2,3,4,5]]
pdf=root/'Kovik-v3-01-05.pdf'
doc=Canvas(str(pdf),pagesize=(1357.333,1083))
doc.setTitle('Kovik   /   01–05')
records=[]
for path in imgs:
 im=Image.open(path)
 assert im.size==(4072,3249)
 b=io.BytesIO();im.save(b,format='JPEG',quality=95,subsampling=0);b.seek(0)
 doc.drawImage(ImageReader(b),0,0,width=1357.333,height=1083);doc.showPage()
 b=io.BytesIO();im.save(b,format='WEBP',quality=89,method=2)
 records.append('data:image/webp;base64,'+base64.b64encode(b.getvalue()).decode())
doc.save();assert len(PdfReader(pdf).pages)==5
template=(root/'viewer.html').read_text().replace('__DATA__',json.dumps(records))
(root/'index.html').write_text(template.replace('/*local*/','body{padding:14px;background:#f7f5ed}'))
(root.parents[2]/'.local/r143/k-map-v3.html').write_text(template)
print(len(template),pdf.stat().st_size)
