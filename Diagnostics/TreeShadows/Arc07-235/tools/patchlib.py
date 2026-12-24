from pathlib import Path
def change(f,a,b,count=1):
 p=Path(f)
 s=p.read_text()
 assert s.count(a)==count,(f,a,s.count(a),count)
 p.write_text(s.replace(a,b))
