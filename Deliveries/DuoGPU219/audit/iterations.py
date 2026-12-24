"""Read-only inventory of frozen copies, reviewer decisions and subsequent deliveries. No shader execution."""
from common import *
from collections import defaultdict,Counter
def rel(p):
 return str(p.relative_to(D))if p and p.is_file()else ''
def fingerprint(p):return sha(p)if p and p.is_file()else ''
def pst(x):
 return datetime.datetime.strptime(x,'%Y-%m-%d %H:%M:%S UTC').replace(tzinfo=datetime.timezone.utc).astimezone(datetime.timezone(datetime.timedelta(hours=-8))).isoformat()
def reply_path(u):
 # S6 went directly to R20b and appended the two R20 responses at the source.
 # Preserve both the assigned folder and the actual receipt path.
 base=D/'jobs'/u['track']/u['folder']/u['id']/'report.md'
 if base.is_file() or (u['track'],u['folder'],u['id'])!=('07','R20','S6'):return base
 frozen=D/'reviews/R20/07/input'
 source=load(frozen/'owner-sources.json')['selected']['S6']
 require(source=='R20b','supersession')
 reply=D/'jobs/07'/source/'S6/report.md'
 require(sha(frozen/'S6/report.md')==sha(reply) and all(t in reply.read_text() for t in ['N07-R5-01','N07-R6-01','J07-R5-01','J07-R6-01']),'missing replies')
 return reply
def build():
 root=D/'reviews'
 roster=rows(root/'roster.csv');quota=rows(root/'neon-quota.csv')
 writers=[json.loads(s)for s in (root/'author-return.jsonl').read_text().splitlines()]
 nr=defaultdict(list);jobs=D/'jobs'
 for r in roster:
  if r['track']!='Q':nr[r['round'],r['track'],r['id']].append(r)
 quota_failed={r['task']for r in quota}
 baseline=sha(D/'baseline/218.sha256');a1=sha(D/'baseline/A1.sha256')
 snapshots={}
 for f in sorted(root.glob('R[0-9]*/[A-Z0-9]*/intake.json')):
  data=load(f);rev=data['revision'];id=data['id']
  if not re.fullmatch('R[0-9]+',rev):continue
  require(data['source']==baseline and data['A1']==a1 and Path(data['code'])==f.parent/'input','unbound copy')
  require(data['manifest']==sha(f.parent/'input.sha256'),'changed manifest '+id+rev)
  snapshots[id,int(rev[1:])]=data
 out=[];ledger=[];summary=[];mismatch=[];cycles=Counter()
 for (id,r),s in sorted(snapshots.items()):
  rev=s['revision'];j=jobs/id/rev;d=root/rev/id;prev=snapshots.get((id,r-1));nexts=snapshots.get((id,r+1));authors=s['authors']
  a,b=s['N'],s['J']
  nfile=j/a/'report.md';jfile=j/b/'report.md';decision=d/'decision.md'
  n,jj=nr[rev,id,a],nr[rev,id,b]
  dec=decision.read_text() if decision.is_file()else ''
  partial=d/'partial.md'
  memo_single=partial.read_text() if partial.is_file() else ''
  if memo_single:
   require(nfile.is_file() and sha(nfile) in memo_single and s['manifest'] in memo_single, 'partial return mixed with paired decision')
  def state(reviewer,events):
   if reviewer.is_file():
    return '已交，配额中止前已落稿' if events and events[-1]['task']in quota_failed else '已交'
   if events:return '配额待补' if events[-1]['task']in quota_failed else '已派待交'
   return '未派，排队'
  def arrivals(events):return '|'.join(x['dispatch_pst'] for x in events)
  delivery=[]
  if dec:
   require(nfile.is_file()and jfile.is_file(),'decision without both')
   for memo in [nfile,jfile]:
    if sha(memo)not in dec:mismatch.append((id,rev,str(memo),'changed after decision'))
  for u in writers:
   if u['delivery']not in ('started','steered','queued'):continue
   same=u['track']==id and u['id']in authors
   for_this=(same and u['phase']=='paired-'+rev)or u['phase']==id+'-'+rev+'-interface' or ('D/reviews/'+rev+'/'+id+'/decision.md')in u['msg']
   if id=='07' and ('paired-batch' in u['phase'])and re.search(r'(?<![0-9A-Z])'+rev+r'(?=$|[^0-9])',u['msg']):for_this=True
   if not for_this:continue
   doc=reply_path(u)
   delivery.append(dict(who=u['id'],when=pst(u['time']),folder=u['folder'],doc=rel(doc),digest=fingerprint(doc),state=u['delivery']))
  main=[x for x in delivery if x['who']in authors]
  selfdone={x['who']for x in main if x['doc']}
  if not dec:status='双稿已齐待裁定'if nfile.is_file()and jfile.is_file()else '待独审'
  elif not main:status='已裁定，暂缓回传'
  elif set(authors)==selfdone:status='双稿回传，答复齐'
  else:status='双稿回传，待补答复'
  single=[dict(who=u['id'],when=pst(u['time']),doc=rel(reply_path(u))) for u in writers if u['delivery'] in ('started','steered','queued') and ('D/reviews/'+rev+'/'+id+'/partial.md') in u['msg']]
  if memo_single and not dec:status='单稿已回传，创意缺稿' if single else '单稿处置，创意缺稿'
  cycles[status]+=1
  request=[x for x in writers if x['track']==id and x['folder']==f'R{r+1}'and x['id']in authors]
  row=dict(track=id,round=rev,parent=f'R{r-1}'if prev else'218/A1',parent_sha256=prev['manifest'] if prev else baseline,
    snapshot=rel(d/'intake.json'),frozen_pst=s['at'],manifest=s['manifest'],A1=a1,authors='|'.join(authors),code_review=a,
    N_models='|'.join(z['model'] for z in n),N_dispatched_pst=arrivals(n),N_state=state(nfile,n),N_path=rel(nfile),N_sha256=fingerprint(nfile),
    ideas= b,J_models='|'.join(z['model'] for z in jj),J_dispatched_pst=arrivals(jj),J_state=state(jfile,jj),J_path=rel(jfile),J_sha256=fingerprint(jfile),
    prior_decision=rel(Path(s['previous']))if s['previous']else '',review_state=status,
    decision=rel(decision),decision_sha256=fingerprint(decision),disposition=' '.join(dec.splitlines()[8:]).strip()if dec else '',
    returned_pst='|'.join(x['who']+' '+x['when']for x in delivery),returned_to='|'.join(x['who']for x in delivery),
    replies='|'.join(x['doc'] for x in delivery if x['doc']),pending='|'.join(x for x in authors if x not in selfdone),
    partial_decision=rel(partial),partial_sha256=fingerprint(partial),single_return='|'.join(x['who']+' '+x['when']for x in single),single_reply='|'.join(x['doc']for x in single if x['doc']),
    development_request=rel(d/'development.md'),next_assigned_pst=min((pst(x['time']) for x in request),default=''),
    successor=nexts['revision'] if nexts else (f'R{r+1} 在途' if request else ''),successor_manifest=nexts['manifest'] if nexts else '',
    next_owners='|'.join(nexts['authors'] if nexts else authors),delivery_mode='源码及静态阅读，未测'if id=='07' else '见分项证据')
  out.append(row)
  for e in delivery:ledger.append(dict(track=id,round=rev,code_review=a,ideas=b,**e))
  if dec and s['manifest']not in dec:mismatch.append((id,rev,'decision','digest absent'))
 for u in writers:
  report=reply_path(u)
  summary.append(dict(track=u['track'],folder=u['folder'],author=u['id'],phase=u['phase'],sent_pst=pst(u['time']),route=u['delivery'],reply=rel(report),reply_sha256=fingerprint(report)))
 require(all('carbon'not in z['model'].lower()for z in roster),'forbidden model')
 print('intakes',len(out),'returned',len(ledger),'messages',len(summary),cycles,'mismatches',len(mismatch))
 if mismatch:print(mismatch[:4])
 return out,ledger,summary,mismatch
def emit(label):
 data=build()
 dest=R if label=='final' else D/'rolls'/slug(label)
 if dest!=R:dest.mkdir()
 output(dest/'iterations.csv',data[0]);output(dest/'feedback.csv',data[1]);output(dest/'work-items.csv',data[2])
 put(dest/'iterations-audit.json',dict(at=now(),hashes={p:sha(dest/p)for p in ('iterations.csv','feedback.csv','work-items.csv')},sources={x:sha(D/'reviews'/x)for x in ('roster.csv','author-return.jsonl','neon-quota.csv')},exceptions=data[-1]))
if __name__=='__main__':emit(sys.argv[1])
