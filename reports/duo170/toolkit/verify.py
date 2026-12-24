"""Use with python3 verify.py. Verify the gallery, photo manifest and measurement references."""
from pathlib import Path
from html.parser import HTMLParser
import csv
import json
import re

root = Path(__file__).resolve().parents[1]
class Album(HTMLParser):
    def __init__(self):
        super().__init__()
        self.headings=[]
        self.photos=[]
        self.downloads=[]
        self.head=False
    def handle_starttag(self, tag, attrs):
        a=dict(attrs)
        if tag=='h2': self.head=True
        if tag=='button' and 'data-path' in a: assert a['data-path']==self.photos[-1]
        if tag=='a':
            assert (root/a['href']).is_file()
            if 'proof169' in a['href']:
                assert a['href']=='../duo166/proof169/'+self.photos[-1]
            if 'download' in a: self.downloads.append((a['href'],a['download']))
        if tag=='img':
            assert len(self.photos)+1==len(self.headings)
            assert self.headings[-1]==a['alt']
            self.photos.append(a['src'])
    def handle_endtag(self, tag):
        if tag=='h2': self.head=False
    def handle_data(self,data):
        if self.head:self.headings.append(data)

g=Album()
g.feed((root/'index.html').read_text())
g.close()
with (root/'shots.csv').open() as f: shots=list(csv.DictReader(f))
assert g.photos==[s['path'] for s in shots]==[f'images/{n:02}.png' for n in range(1,57)]
assert g.downloads==[(path,Path(path).name) for path in g.photos]
for title,s in zip(g.headings,shots):
    assert title.startswith(s['id']+'　') and title.endswith(s['scene'])
    assert ('白天','黄昏','落日','夜间')[int(s['period'])] in title
for d in (root/'evidence').glob('full*'):
    log=json.loads((d/'run.json').read_text())
    assert log['mode']=='timing' and log['ids']==[s['id'] for s in shots]
    assert log.get('mist_test') is None and not log.get('full_mirror',False)
    assert d.name.startswith('full'+str(log['build']))
for doc in ('impact.md','README.md'):
    for link in re.findall(r'\]\(([^)]+)\)',(root/doc).read_text()):
        assert (root/link.split('#')[0]).exists(),link
print('OK. Verified 56 ordered captions, originals and downloads, all long runs and report links.')
