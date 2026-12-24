from pathlib import Path
import re
import base64
from html.parser import HTMLParser
class Review(HTMLParser):
    def __init__(self):
        super().__init__()
        self.qty=self.links=self.charts=0
        self.n=None
    def handle_starttag(self,tag,a):
        a=dict(a)
        if tag=='article':
            assert a['id']==f'shot{self.qty+1:02}'
            self.n=a['id'][4:]
            self.h=False
        if tag=='h3':
            self.h=True
        if tag=='svg':
            assert re.fullmatch(r'0 0 360 46',a['viewbox'])
            self.charts+=1
        if tag=='a':
            name=a['href']
            assert Path(name).is_file(), name
            if self.n is not None:
                assert name in (f'images/{self.n}.png',f'proof169/images/{self.n}.png')
            self.links+=1
        if tag=='img':
            self.qty+=1
            assert self.h and self.n==f'{self.qty:02}'
            assert a['alt'].startswith(self.n)
            assert base64.b64decode(a['src'].split(',')[1])==Path(f'proof169/thumbs/{self.n}.jpg').read_bytes()
    def handle_endtag(self,tag):
        if tag=='article':self.n=None

data=Path('index.html').read_text()
v=Review()
v.feed(data)
assert v.qty==v.charts==56
print(v.qty,'images + charts and',v.links,'local links verified')
Path('/tmp/sky166/web-check.js').write_text(data.split('<script>')[1].split('</script>')[0])
