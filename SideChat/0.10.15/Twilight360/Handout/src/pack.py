from pathlib import Path
from base64 import b64encode
from subprocess import run
import sys
root = Path(__file__).resolve().parent.parent
entry = root/'src/app.js'
if len(sys.argv)>1:entry = Path(sys.argv[1]).resolve()
esbuild = str(root.parent/'checks/esbuild') if (root.parent/'checks/esbuild').is_file() else 'esbuild'
js=run([esbuild,str(entry),'--loader:.glsl=text','--bundle','--minify','--format=iife','--legal-comments=inline'],capture_output=True,check=True).stdout.decode()
js='/*\n'+(root/'src/LICENSE').read_text()+'*/\n'+js
output = root/'SkyArc-Twilight360.html' if len(sys.argv)<3 else Path(sys.argv[2])
html=(root/'src/frame.html').read_text()
plates = (root/'src/plates.html').read_text()
for n in ("01","02","03","29","35","38"):
    encoded=b64encode((root/f"reference/{n}.jpg").read_bytes()).decode()
    plates=plates.replace("ref:"+n,"data:image/jpeg;base64,"+encoded)
html=html.replace('<details id="guide">',plates+'<details id="guide">').replace('</style>',(root/'src/plates.css').read_text()+'</style>')
output.write_text(html.replace('/*bundle*/',js.replace('</script','<\\/script')))
