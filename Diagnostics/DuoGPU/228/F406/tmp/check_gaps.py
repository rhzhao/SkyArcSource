from audit_gaps import sequence
from pathlib import Path
expected=[Path(str(i))for i in range(10)]
events=[(i*2,i*2+1,f) for i,f in enumerate(expected,10)]
assert sequence(events,expected)==0
bad=[]
for n in range(1,len(events)):
    prior=events[n-1]
    bad.append(events[:n]+[(prior[1],prior[1]+.5,Path('rejected/extra'))]+events[n:])
    bad.append(events[:n]+[(prior[1]-.01,events[n][1],expected[n])]+events[n+1:])
for n in range(len(events)):
    bad.append(events[:n]+events[n+1:])
bad.append([(0,22,Path('outside'))]+events)
bad.append(events+[(38,50,Path('outside'))])
for test in bad:
    try:sequence(test,expected)
    except (AssertionError,RuntimeError,ValueError):pass
    else:raise RuntimeError('accepted '+str(test))
print('valid positive, rejected',len(bad))
