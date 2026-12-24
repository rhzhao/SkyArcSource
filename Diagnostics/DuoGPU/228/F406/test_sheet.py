from render import *
import re
def demo(path,mode):
    html=(path/'index.html').read_text()
    html=re.sub(r'"original":"/Volumes/[^"]+\.png"','"original":"on-disk"',html)
    html=html.replace("img.src='originals/'+p.file","img.dataset.file=p.file")
    html=html.replace('</head>',"""<style>body{margin:0}body>*:not(main){display:none!important}#pictures,#proof,#people{display:none!important}</style></head>""")
    if mode=='brief':
        html=html.replace('</head>',"""<style>.box .line,.legend,.chart,#hint,#records,#check,.box details,#fixed,#series{display:none!important}.line~div{display:none!important}#flight{margin-bottom:0}</style></head>""")
    if mode=='profile':
        html=html.replace('</head>',"""<style>main>*:not(#flight),#flight>.row,#flight>.box>*:nth-child(-n+3),#records,#check,.box details{display:none!important}#flight{margin:0}</style></head>""")
    if mode=='stills':
        html=html.replace('</head>',"""<style>main>*:not(#fixed){display:none!important}#fixed{margin:0}</style></head>""")
    (P/f'tmp/ui-{mode}.html').write_text(html)
if __name__=='__main__':
    path=OUT if sys.argv[1]=='final' else P/'tmp'/('preview-'+sys.argv[1])
    for mode in ['brief','profile','stills']:demo(path,mode)
