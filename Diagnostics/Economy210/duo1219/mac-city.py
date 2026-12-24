import os,pathlib,csv,shutil,subprocess,hashlib,sys
d=pathlib.Path(os.environ['D']);r=pathlib.Path(os.environ['R']); old=d/'mac-seven'; new=d/'mac-eight'
old.mkdir(exist_ok=True);new.mkdir(exist_ok=True)
meta=list(csv.DictReader((r/'cameras.csv').open()))
base=list(csv.DictReader(next((d/'photos/E0').glob('*/data/flight.csv')).open()))
ids=[int(x['id']) for x in base if x['city']=='1']
assert ids==[2,3,4,5,6,7,12,13]
files='route.csv move.csv move-groups.csv still.csv still-groups.csv chart.html inline.html Report.md checks.sha256'.split()
for fname in files:
 if not (old/fname).exists():shutil.copyfile(r.parent/fname,old/fname)
for fname in ('whole_out.py','metrics.py','report.py','chart.py','inline.py'):
 code=(d.parent/fname).read_text().replace('[2,3,5,6,7,12,13]',str(ids))
 if fname=='report.py':
  code=code.replace('02、03、05、06、07、12、13 及黄昏对应的七段','02、03、04、05、06、07、12、13 及黄昏对应的八段').replace('本轮未操作实体手机。','此页仅含 Mac 和模拟器结果。').replace('## 先看值得移植的地方','> 12 月 19 日更正　按真机 flight.csv 的 city 标志补入 04、18 湖畔滚转。原来每时段统计了 7 段，现为 8 段。逐段及全程计时不变。[旧版归档]('+str(old/'route.csv')+') · [iPhone Duo 真机结果](DuoPhone/Report.md)\n\n## 先看值得移植的地方')
 (new/fname).write_text(code)
 subprocess.run([sys.executable,'-B',new/fname],env=dict(os.environ,D=str(d.parent),R=str(new)),check=True,stdout=subprocess.DEVNULL)
def rows(root,x):return list(csv.DictReader((root/x).open()))
assert rows(old,'route.csv')[:28]==rows(new,'route.csv')[:28]
for f in ('move.csv','still.csv'):
 for a,b in zip(rows(old,f),rows(new,f)):
  if a['id'] in ('04','18'):a['city']='1'
  assert a==b
for a,b in zip(rows(old,'route.csv')[-4:],rows(new,'route.csv')[-4:]):
 if 'city' in a['group']:assert b['n_legs']=='8'
 else:assert a==b
 print(a['group'],b['E'],b['R'],b['B'],b['BE_pct'])
for f in files[:-1]: shutil.copyfile(new/f,r.parent/f)
s=''
for line in (old/'checks.sha256').read_text().splitlines():
 f=line.split('  ',1)[1];s+=hashlib.sha256((r.parent/f).read_bytes()).hexdigest()+'  '+f+'\n'
(r.parent/'checks.sha256').write_text(s)
