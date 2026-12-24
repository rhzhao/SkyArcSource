from pathlib import Path
p=Path(__file__).with_name('extend159c.py')
s=p.read_text()
for n,dim in [('w',2853),('h',2007)]:
 a=f"','let {n} = deck.args.contains(\"--duo\") &&"
 b=f"','let {n} = (deck.args.contains(\"--duo\") && deck.quality == .native && deck.args.contains(\"--match-full\")) ? UInt32({dim}) : deck.args.contains(\"--duo\") &&"
 assert s.count(a)==1
 s=s.replace(a,b)
p.with_name('extend159final.py').write_text(s)
