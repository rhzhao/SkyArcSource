"""Precommitted replacement for a heat-disqualified BAAB, never a retest of a valid failure."""
from block_review import *
from timed import folder,execute,valid_count
def select():
 prior=load(D/'rolls/deepenReview0/assessment.json')
 recomputed,_=assess(221,0,'deepen',NOISE[0],DEEP[0])
 require(prior==json.loads(json.dumps(recomputed,allow_nan=False)),'baseline disagreement')
 orig,nxt=prior['trials']
 require(orig['tag']=='fBr'and 'thermal change'in orig['reasons'] and 'unequal heat'in orig['reasons']and not orig['eligible'],'not heat mismatch')
 require(nxt['tag']=='fBreve' and nxt['eligible'],'ABBA not eligible')
 require(valid_count(0)+4+16+8<=68,'reserve full balanced and native AA')
 return prior
def run():
 prior=select()
 execute(221,'fBr2','deepen',0,1,'F','BAAB',repeat='fBr')
def evaluate():
 prior=select()
 d=folder(221)
 x=verify(d/'fBr2')
 controls=[verify(d/k) for k in NOISE[0]]
 p=x['plan']
 require(p['repeat']=='fBr' and p['period']==0 and p['quality']==1 and p['stage']=='deepen'and p['order']=='BAAB'and p['lock']==verify(d/'fBr')['plan']['lock'],'retest mismatch')
 other=verify(d/'fBreve')
 ids=[r['run'] for y in controls+[x,other,verify(d/'fBr')] for r in y['records']]
 require(len(set(ids))==20,'reused flight')
 evidence=[check_source(r,'deepen')for r in x['records'] if not r['issues']]
 tests=[candidate(x,controls),candidate(other,controls)]
 out=D/'rolls/deepenRetry0';out.mkdir()
 if evidence:output(out/'runs.csv',evidence)
 put(out/'assessment.json',dict(stage='deepen',build=221,period=0,controls=NOISE[0],trials=tests,excluded=prior['trials'][0],valid_budget=valid_count(0),advance_to_balanced=all(v['eligible'] for v in tests),permitted_for_release=False,prior=sha(D/'rolls/deepenReview0/assessment.json'),hashes={a['plan']['block']:a['digest']for a in controls+[x,other]},code=sha(Path(__file__)),policy=sha(D/'reviews/measure/retry-policy-221.md')))
 for v in tests:print(v['tag'],v['eligible'],v['reasons'],v['metrics']['dome'],v['notes'])
if __name__=='__main__':{'approve':select,'execute':run,'evaluate':evaluate}[sys.argv[1]]()
