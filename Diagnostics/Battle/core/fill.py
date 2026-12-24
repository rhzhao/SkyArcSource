import subprocess,sys,pathlib,os
base=pathlib.Path.cwd()
def cp(s,t):
 if t.is_symlink(): return
 if not t.exists():
  if s.is_symlink(): t.symlink_to(os.readlink(s))
  else: subprocess.run(['cp','-cR',str(s),str(t)],check=True)
 elif t.is_dir() and s.is_dir():
  for p in s.iterdir():
   if p.name=='.git': continue
   cp(p,t/p.name)
for tag in sys.argv[1:]:
 cp(base,base.parent/tag)
 print(tag,flush=True)
