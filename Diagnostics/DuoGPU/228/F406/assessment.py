"""Read completed trial packets. All values use same-build baselines. No launches."""
from pairs import *
def snapshot(k):
    root=P/f'R{k}'
    spec=load(P/'snapshots'/f'b{k+224}'/'spec.json')
    screen=load(root/'screen.json')
    require({a['other'] for a in screen}=={'A',*spec['arms']},'arms missing')
    photos=[]
    for t in screen:
        require(t['build']==k+224 and t['base']=='F' and t['period'] in (0,1),'pair identity')
        effects={key:round(t[key]['saved'],5) for key in ('town','dome','east','route')}
        photos.append(dict(round=k,build=k+224,period=t['period'],arm=t['other'],Fheat=t['heat'][0],heat=t['heat_new'][0],Fpower=t['power'][0],power=t['power_new'][0],source_sha=sha(root/'screen.json'),valid=t['eligible'],status='; '.join(t['issues']),equal_bytes=t['bytes_equal'],different=sum(t['pixels']),images=len(t['pixels']),F_town_ms=t['town']['ref'],new_town_ms=t['town']['new'],F_dome_ms=t['dome']['ref'],new_dome_ms=t['dome']['new'],F_east_ms=t['east']['ref'],new_east_ms=t['east']['new'],F_route_ms=t['route']['ref'],new_route_ms=t['route']['new'],saved_pct=t['town']['pct'],over_floor=bool(t['eligible'] and t['period']==0 and t['other']!='A' and t['town']['over_min']),F_startup_ms=t['init'][0],startup_ms=t['init'][1],F_peak=t['rss'][0],peak=t['rss'][1],F_uploads=t['uploads'][0],uploads=t['uploads'][1],F_charge=t['charge'][0],charge=t['charge'][1],**{'saved_'+key+'_ms':v for key,v in effects.items()}))
    return photos
def judgement(k):
    pics=snapshot(k)
    held=load(P/f'R{k}'/'hold.json')['held'] if (P/f'R{k}'/'hold.json').exists() else {}
    for arm in dict.fromkeys(i['arm'] for i in pics if i['arm']!='A'):
        pair=[i for i in pics if i['arm']==arm]
        gate=len(pair)==2 and all(i['valid']for i in pair)
        gain=[i['saved_'+key+'_ms'] for i in pair for key in ('town','dome','east','route')]
        state='可作筛选' if gate and arm not in held else '拒收'
        if gate and all(x<0 for x in gain):state='全慢即停'
        print(k,arm,state,[(i['different'],i['status'],round(i['saved_pct'],2))for i in pair],gain)
def check_pictures(block):
    k=block['stage']; pics=snapshot(k)
    for arm in set(block['order'])|{'A'}:
        if arm=='F':continue
        v=[x for x in pics if x['arm']==arm]
        require(len(v)==2 and {x['period']for x in v}=={0,1} and all(x['different']==0 for x in v),'two unchanged periods required')
        if arm!='A':
            require(all(x['valid'] for x in v),'candidate image conditions')
            require(any(x['saved_'+z+'_ms']>=0 for x in v for z in ['town','dome','east','route']),'all windows slower')
            hold=P/f'R{k}/hold.json'
            require(not hold.exists() or arm not in load(hold)['held'],'held arm')
        elif not all(x['valid']for x in v):block['alerts'].append('定点 A 与 F 条件未齐，只核图。实飞独立核热状态')
    return True
def report(block):
    r=oneblock(block)
    d=r['detail']
    b=r['build']
    check_pictures(r)
    a=[x for x in d if x['zone']=='town']
    def sep(key):
        return ','.join(str(x[key])for x in a)
    print('town upload',sep('uploads'),sep('bytes'),'overlap',sum(x['overlap']for x in a),sum(x['pairs']for x in a))
    brief(block)
if __name__=='__main__':
    for x in sys.argv[1:]:
        if x.isdigit():judgement(int(x))
        else:report(x)
