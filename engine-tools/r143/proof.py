import build as b
from pathlib import Path
from PIL import Image
b.ROOT=b.CACHE/'proof';b.ROOT.mkdir(exist_ok=True,parents=True)
for agent in b.DIRS:
 (b.ROOT/agent).mkdir(exist_ok=True)
 (b.ROOT/agent/'history.md').write_text('\n'.join([f"## {i+1:02} {p} 暂用标题\n### 全境\n"+'城镇沿河口生长。'*44+'\n### 河口城区\n'+'桥头小巷与港口。'*33 for i,p in enumerate(b.LABELS)]))
entries=[e for agent in b.DIRS for e in b.split_history(b.ROOT/agent/'history.md')]
print(entries[0]['title'],entries[-1]['title'])
for key,fmt in [('inline','WEBP'),('book','JPEG')]:Image.new('RGB',(470,345),'#445D71').save(b.CACHE/('proof'+key),format=fmt)
rows=[dict(e,id=f'{i+1:02}',size=[470,345],author=b.NAMES[i//28],scale=b.VIEWS[i%2],era=b.LABELS[i%28//2],sha='proof') for i,e in enumerate(entries)]
b.web(rows,'inline')
b.book(rows)
