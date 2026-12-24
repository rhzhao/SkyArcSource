"""Record previous and replacement full shots side by side, do not merge frames."""
from collect import *
from collections import Counter
def audit(k):
    records=[]
    for proof in sorted((P/f'R{k}/rejected').glob('*.receipt.json')):
        metadata=load(proof)
        d=proof.parent/metadata['to'];new=P/'runs'/metadata['label']
        require(all(sha(d/p)==sig for p,sig in metadata['files'].items()),'retained original')
        require(all(sha(d/'comparisons'/p)==sig for p,sig in metadata['evidence'].items()),'retained pairs')
        before,after=[load(f/'spec.json') for f in (d,new)]
        require(before['build']==after['build']==k+224 and before['arm']==after['arm'] and before['period']==after['period'],'different arm')
        require(before['label']!=after['label'],'duplicate ID')
        counts=Counter(int(i['thermal']) for i in rows(new/'data/flight.csv'))
        eq=[sha(d/'data'/img.name)==sha(img)for img in sorted((new/'data').glob('*.png'))]
        require(len(eq)==5 and all(eq),'replacement changed')
        require(sum(counts.values())==690,'incomplete')
        row=dict(build=k+224,period=before['period'],arm=before['arm'],old=before['label'],new=after['label'],old_thermal=metadata['heat_counts'],new_thermal=counts,original=str(d),proof=str(proof),matches=sum(eq))
        print(row['arm'],row['old_thermal'],row['new_thermal'],row['matches'])
        records.append(row)
    return records
if __name__=='__main__':
    ks=list(map(int,sys.argv[1:]))
    for k in ks:audit(k)
