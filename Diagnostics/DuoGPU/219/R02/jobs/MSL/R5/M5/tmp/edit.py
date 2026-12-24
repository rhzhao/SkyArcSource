from pathlib import Path
def sub(file,old,new,n=1):
 p=Path(file);s=p.read_text()
 assert s.count(old)==n,(file,old,s.count(old))
 p.write_text(s.replace(old,new))
def span(file,start,end,new):
 p=Path(file);s=p.read_text();i=s.index(start);j=s.index(end,i)
 p.write_text(s[:i]+new+s[j:])
