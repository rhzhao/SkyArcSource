"""Where main-colour deviations sit and what they equal. Existing images only. -> events.csv, events.json"""
import csv, json
from pathlib import Path
import numpy as np
H = Path(__file__).resolve().parent; M = H.parents[2]/'maclab'
def im(r, s, l='main'):
    w, h = (768,541) if l == 'planar' else (1536,1081); p = M/r/(f'{l}/' if l != 'post' else '')/f'{s}-0000.bgra'; return np.fromfile(p,'u1').reshape(h,w,4).astype(int)
EV = [('D',550,'xmotion01-F1','xmotion01-D'),('D',534,'x550c-F1','x550c-D'),('D',314,'x550c-F1','x550c-D'),('F',523,'x550c-F2','x550c-F1'),('F',530,'x550c-F2','x550c-F1'),
      ('F',314,'stage1-a','stage1-c'),('F',322,'stage1-a','stage1-c'),('F',333,'stage1-a','stage1-c'),('F',523,'stage1-a','stage1-b')]
F550, N550 = im('x550a-F1',550), im('x550a-N',550); facade = (N550.max(2) == 0) & (F550[...,:3].max(2) > 0)          # no stencil mark: facade never lit
rows, out = [], []
for kind, s, good, bad in EV:
    f, d = im(good,s), im(bad,s); q = np.argwhere((f != d).any(2)); prev = im(bad,s-1); pk = int(np.abs(f-d).max())
    post = np.abs(im(good,s,'post')-im(bad,s,'post')).max(2); other = []
    for y, x in q:
        # A record copied whole from another pixel of this frame must give that pixel's own colour, because lighting reads nothing else per pixel.
        same = (f == d[y,x]).all(2); same[y,x] = False; w = [int(same[max(0,y-r):y+r+1, max(0,x-r):x+r+1].sum()) for r in (1,2,16)]
        rows.append(dict(kind=kind, frame=s, run=bad, x=int(x), y=int(y), tile=f'{x//32}:{y//32}', majority_bgr=' '.join(map(str,f[y,x,:3])), here_bgr=' '.join(map(str,d[y,x,:3])), peak=int(np.abs(f[y,x]-d[y,x]).max()),
            equals_previous_frame_same_place=bool((prev[y,x] == d[y,x]).all()), black=bool(d[y,x,:3].max() == 0), same_colour_within_1=w[0], within_2=w[1], within_16=w[2],
            facade_in_no_mark_control=bool(facade[y,x]) if s == 550 else '', whole_3x3_facade=bool(facade[y-1:y+2,x-1:x+2].all()) if s == 550 else ''))
    out.append(dict(kind=kind, frame=s, run=bad, main_px=len(q), main_peak=pk, box=[int(v) for v in (*q.min(0)[::-1], *q.max(0)[::-1])], tiles=len({(y//32,x//32) for y,x in q}), post_px=int((post>0).sum()), post_peak=int(post.max()), mirror_equal=bool((im(good,s,'planar') == im(bad,s,'planar')).all())))
def post(r, s, n=0): return np.fromfile(M/r/f'{s}-{n:04}.bgra','u1').reshape(1081,1536,4).astype(int)
only = []                                                                                                              # F runs that kept only the final picture
for r, s, n in (('ff123-b',296,0),('ff8-a',325,4),('r2c-f2',524,0),('r2c-f2',558,0)):
    d = np.abs(post(r,s,n)-post('stage1-a',s)).max(2); only.append(dict(kind='F', frame=s, run=r, post_px=int((d>0).sum()), post_peak=int(d.max())))
w = csv.DictWriter(open(H/'events.csv','w',newline=''), rows[0]); w.writeheader(); w.writerows(rows)
lit = np.where(facade[...,None], 0, F550); leak = int(((N550[...,:3] != lit[...,:3]).any(2) & ~facade).sum())
j = dict(events=out, F_final_picture_only=only, frame_550_control=dict(facade_px=int(facade.sum()), blended_over_facade_px=leak, black_in_F_px=int(((F550[...,:3].max(2)==0)).sum())))
(H/'events.json').write_text(json.dumps(j, indent=1)+'\n'); [print(o) for o in out+only]; print(j['frame_550_control']); [print({k: v for k, v in r.items() if k in ('kind','frame','x','y','tile','peak','equals_previous_frame_same_place','same_colour_within_1','within_2','within_16','facade_in_no_mark_control')}) for r in rows]
