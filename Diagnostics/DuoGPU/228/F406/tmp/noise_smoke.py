from pairs import *
for a,b,c,d,e in [('F','F','F','F','same_code'),('F','A','A','F','calibration'),('A','F','F','A','calibration'),('F','FW','FW','F','candidate'),('FC','F','F','FC','candidate')]:
    names=[a,b,c,d]
    x,y,straight=labels(names)
    q=kindof(x,y)
    assert q==e,(names,e)
    order=[0,3,1,2] if straight else [1,2,0,3]
    for metric in ['fps','p99_ms','worst','town_gpu','charged_bytes','uploads']:
        m=metric_info(metric,[10,11],[13,14],q)
        assert m['delta']==m['abs_delta']==3
        assert (m['better']is None)==(q=='same_code' or metric in ('uploads','charged_bytes'))
        if m['better']is not None:assert m['better']==3*(1 if metric in ('fps','worst')else-1)
    assert all(names[i]==x for i in order[:2])and all(names[i]==y for i in order[2:])
print('30 metric role cases passed')
