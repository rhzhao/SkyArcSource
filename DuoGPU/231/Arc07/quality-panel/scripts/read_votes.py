"""Read a pasted short code (stdin) or an exported ballot path. Purely local, no writes.
Does not name any variant, count controls or report scores until the ballot is sealed.
Returned answers are observations. No algorithm is admitted or rejected automatically.
"""
import json, re, sys, zlib
from pathlib import Path
q=Path(__file__).resolve().parents[1]
deck_id=(q/'private/deck-id').read_text().strip()
groups=['F219','P1B','FT','FH','FB','GS','X2','TILE','D3','V']
choices=['暂未选择','优先看动态','保留观察','不再考虑']
def require(test):
    if not test:raise ValueError('评分文件或短码与题单不符，请保留原文。')
def checksum(s):
    return '%08x'%zlib.crc32(s.encode('utf-8'))
def decode(doc):
    doc=doc.lstrip('\ufeff').strip()
    require(len(doc)<=150000)
    if doc.startswith('AQ1-'):
        m=re.fullmatch(r'AQ1-([a-f0-9]{10})-([LB])-([SsDdM0-5-]{24}\.[SsDdM0-5-]{24}\.[SsDdM0-5-]{24})(?:-([0-3]{10}))?-([a-f0-9]{8})',doc)
        require(m and m[1]==deck_id and checksum(doc[:-9])==m[5])
        sealed=m[2]=='L'
        require(sealed==bool(m[4]))
        decisions={k:choices[int(n)] for k,n in zip(groups,m[4] or '') if n!='0'}
        answers=[];seq=m[3].replace('.','')
        for i in range(0,72,3):
            part=seq[i:i+3]
            if part in ('---','M00'):
                answers.append(dict(mode='motion' if part=='M00' else '',X=None,Y=None,motion=part=='M00',note=''))
            else:
                require(re.fullmatch('[SsDd][1-5][1-5]',part))
                answers.append(dict(mode='same' if part[0] in 'Ss' else 'diff',X=int(part[1]),Y=int(part[2]),motion=part.islower(),note=''))
        src='short'
    else:
        parsed=json.loads(doc)
        v=parsed['value']
        require(v['format']=='Arc07/1' and v['deck']==deck_id)
        require(checksum(json.dumps(v,ensure_ascii=False,separators=(',',':')))==parsed['check'])
        r=v['response']
        require(r['id']==deck_id and type(r['at'])==int and 0<=r['at']<24)
        answers=r['answers'];decisions=r['decisions'];sealed=r['locked'];src='file'
    require(type(answers) is list and len(answers)==24 and type(sealed) is bool)
    require(type(decisions) is dict and (sealed or not decisions))
    require(all(k in groups and v in choices for k,v in decisions.items()))
    n=0
    for a in answers:
        mode=a['mode'];x=a['X'];y=a['Y']
        require(mode in ('','same','diff','motion') and type(a['motion']) is bool)
        require(isinstance(a['note'],str) and len(a['note'].encode('utf-16-le'))<=440)
        require(all(v is None or (type(v) is int and 1<=v<=5) for v in (x,y)))
        if mode in ('','motion'):require(x is None and y is None and (not mode or a['motion']))
        if mode=='same':require(x==y)
        if mode=='motion' or x is not None and y is not None:n+=1
    report=dict(deck=deck_id,sealed=sealed,completed=n,source=src)
    if not sealed:return report
    require(n==24)
    rows=json.loads((q/'private/meta.json').read_text())
    cases=[];other=[]
    for card,a in zip(rows,answers):
        row={k:card[k] for k in ['id','device','where','period','kind','origin']}
        row.update({k:a[k] for k in ['mode','motion','X','Y','note']})
        if card['kind']=='case':
            t=card['target']
            row.update(groups=card['groups'],candidate=a[t],reference=a['Y' if t=='X' else 'X'])
            cases.append(row)
        else:other.append(row)
    require(len(cases)==18 and len(other)==6)
    report.update(cases=cases,controls=other,decisions={k:decisions.get(k,choices[0]) for k in groups})
    return report
if __name__=='__main__':
    try:
        text=Path(sys.argv[1]).read_text() if len(sys.argv)>1 else sys.stdin.read(150001)
        print(json.dumps(decode(text),ensure_ascii=False,indent=2))
    except (ValueError,KeyError,AttributeError,TypeError,IndexError,OSError,RecursionError):
        sys.exit('未读取，记录不完整、格式不符或题单不一致。')
