from checks import *
p=Path(os.environ['D'])/'duo-now'
k=sys.argv[1]
images_list=[]; info={}
for label,arm in zip('abcd','ABCA'):
 d=p/('mac-'+k+label)
 m=view(d/'data',arm,expected=690,p=1)
 assert 'Duo218 arm='+arm in (d/'run.log').read_text()
 info[label]=m;print(m,flush=True)
 assert tuple(m['size'])==(1536,1081,2853,2007),m
assert info['b']['hidden_sea']==73
sea=table(p/('mac-'+k+'b/data/route218.csv'))
assert [int(x['serial'])-61 for x in sea if x['hidden_sea']=='1']==list(range(557,630))
for j in 'bcd':
 f0=table(p/('mac-'+k+'a/data/flight.csv'))
 fx=table(p/('mac-'+k+j+'/data/flight.csv'))
 assert all(all(x[l]==y[l] for l in ('id','t','x','y','z','speed','bank','period','weather','quality','rt','fx')) for x,y in zip(f0,fx))
for label in 'dbc':
 for key in ['01','02','03','04']:
  i=images(p/('mac-'+k+'a')/'data',p/('mac-'+k+label)/'data',key)
  images_list.append(dict(slot=label,**i)); print(label,i['id'],i['pixels'],i['max'],flush=True)
dump(p/(k+'-macgate.json'),dict(meta=info,diff=images_list))
assert all(row['over8']==0 for row in images_list) and all(row['max']<=3 for row in images_list if row['slot']=='d'), 'Inspect image deviations before installation'
assert ('Arc07' in (p/('mac-'+k+'tour')/'run.log').read_text())
base=p/'build/iPhoneOS/SkyArc Apple.app'
checks=dict(binary=sha(base/'SkyArcApple'),info=sha(base/'Info.plist'),manifest=sha(p/(k+'.sha256')),shots=sha(p/(k+'-macgate.json')))
assert checks['binary'] in (p/('logs/pkg-'+k+'.txt')).read_text()
for suite in ['native','flight']:
 text=(p/('logs/test-'+suite+'-'+k+'.txt')).read_text()
 assert 'test result: ok' in text and 'FAILED' not in text
dump(p/(k+'.valid'),checks)
