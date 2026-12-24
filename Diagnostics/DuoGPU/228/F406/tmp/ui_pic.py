from pathlib import Path
import base64,os,sys,re
root=Path(os.environ['OUT'])
p=Path('tmp/preview-'+sys.argv[1]+'/index.html')if sys.argv[1]!='final' else root/'index.html'
doc=re.sub(r'"original":"/Volumes/[^"]+\.png"','"original":"on-disk"',p.read_text())
label=sys.argv[2]; number,arm=label.split('-')
doc=doc.replace("img.src='originals/'+p.file","img.dataset.file=p.file;img.src=imgSource")
data=base64.b64encode((root/'originals'/(label+'.png')).read_bytes()).decode()
doc=doc.replace('const D=JSON.parse', "const imgSource='data:image/png;base64,"+data+"';const D=JSON.parse")
doc=doc.replace('staff();receipts();',f"staff();receipts();step={int(number)-1};rightArm='{arm}';pictures();"+("el('zoom').click();"if len(sys.argv)>3 else''))
doc=doc.replace('</head>',"""<style>body{margin:0}body>*:not(main),main>*:not(#pictures){display:none!important}#pictures{margin:0}</style></head>""")
Path('tmp/ui-img.html').write_text(doc)
