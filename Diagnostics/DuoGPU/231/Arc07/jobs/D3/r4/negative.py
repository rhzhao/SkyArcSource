"""Synthetic in-memory faults on frozen inputs. Never writes a substitute image."""
from common import *
from verify import load,accepted,gates,signed,measures,overlap,NPIX
from copy import deepcopy
def expect(name,expected,fn,log):
    try:ans=fn()
    except ValueError as e:
        assert str(e)==expected,(name,str(e),expected)
        actual=str(e)
    else:
        assert ans is not None and ans==expected,(name,ans,expected)
        actual=ans
    log.append([name,expected,actual])
def test():
    _,obs,a,b,cut,t,seq=load()
    table_log=[]
    def command(name,k,i,field,new,why):
        e=deepcopy(obs);entry=e[k][i];assert entry[field]!=new
        entry[field]=new
        expect(name,why,lambda:accepted(*e),table_log)
    for name,row,col,value in [('S_hidden_original',2,9,'0'),('Z_hidden_original',3,9,'0'),('Z_old_offset',4,11,'1517604'),
        ('Z_shift_4B_legal',3,11,'4'),('S_zero_offset',2,11,'0'),('O_wrong_role',1,2,'S'),
        ('copy_crc_only',3,15,'749304532'),('body_crc_only',3,14,'1680489434'),('staged_count_only',1,12,'4470900'),
        ('vertex_crc_only',3,16,'4167147353'),('VB_offset',1,10,'4'),('ordinal',3,4,'7')]:
        command(name,0,row,col,value,'physical')
    for name,row,col,value in [('wrong_rep',9,1,'0'),('wrong_width',9,5,'2'),('alternate',9,6,'1'),('wrong_page',9,2,'8')]:
        command(name,1,row,col,value,'logical')
    for name,i,col,new in [('mode',2,'mode','F'),('shader',3,'shader','wrong'),('switch',4,'switches','1'),('pages',1,'pages','21')]:
        command(name,2,i,col,new,'route')
    for name,i,col,new in [('day',1,'t','14.2'),('pose',3,'eye_z','5.4'),('read_uploads',3,'uploads','1'),
        ('planar',2,'planar','false'),('library',2,'library','1'),('rt',2,'rt','false')]:
        command(name,3,i,col,new,'observation')
    command('order_time',3,4,'gpu_start',obs[3][2]['gpu_start'],'completion')
    for name,k,why in [('lost_binding',0,'physical'),('lost_draw',1,'logical'),('lost_warm_route',2,'repeats'),('lost_warm_obs',3,'repeats')]:
        x=deepcopy(obs);x[k].pop(0 if k>=2 else 1)
        expect(name,why,lambda:accepted(*x),table_log)
    x=deepcopy(obs);u,v=x[1][8:10];u[4]=v[3]='379404'
    assert all((int(d[4])-int(d[3]))%3==0 for d in [u,v])
    assert sum(int(d[4])-int(d[3]) for d in [u,v])==1497126
    expect('coverage_preserving_cut_shift', 'logical',lambda:accepted(*x),table_log)
    x=deepcopy(obs);x[1][8],x[1][9]=x[1][9],x[1][8]
    expect('reordered_identical_set','logical',lambda:accepted(*x),table_log)
    x=deepcopy(obs);x[1].append(x[1][-1])
    expect('extra_draw','logical',lambda:accepted(*x),table_log)
    # All command-only faults keep the same full-frame bytes in all arms.
    assert gates(a,b,cut,seq)=='zero_equals_split'
    def mod(buf,i):
        q=bytearray(buf);q[i]^=1;return bytes(q)
    expect('F_drift','F drift',lambda:gates(a,mod(b,0),cut,seq),table_log)
    expect('lost_positive_control','reference vanished',lambda:gates(a,b,a,seq),table_log)
    expect('missing_Z','size',lambda:gates(a,b,cut,seq[:-1]),table_log)
    for label,k,target in [('O_drift',5,'original control'),('S_drift',1,'copy control'),('Z_drift',3,'zero drift')]:
        rx=list(seq);rx[k]=mod(rx[k],-1)
        expect(label,target,lambda:gates(a,b,cut,rx),table_log)
    rx=list(seq);rx[0]=rx[5]=t
    expect('stable_wrong_anchor','original control',lambda:gates(a,b,cut,rx),table_log)
    rx=list(seq);rx[1]=rx[4]=a
    expect('both_same_offset_arms_differ','copy control',lambda:gates(a,b,cut,rx),table_log)
    rx=list(seq);rx[2]=rx[3]=a
    expect('both_zero_equal_uncut','zero_equals_F',lambda:gates(a,b,cut,rx),table_log)
    rx[2]=rx[3]=t
    expect('both_zero_equal_TILE','different_pattern',lambda:gates(a,b,cut,rx),table_log)
    rx[2]=rx[3]=mod(cut,-1)
    expect('both_zero_alpha_only','different_pattern',lambda:gates(a,b,cut,rx),table_log)
    d=signed(cut,rx[2]);assert d=={NPIX-1:(0,0,0,-1)} and measures(d)==[1,1,0,0,1]
    dc=signed(a,cut);rev=signed(cut,a)
    assert overlap(dc,rev)==[0,614,0,0] and measures(dc)==measures(rev)
    table_log.append(['reverse_same_support_abs','614 unequal signed','614 unequal signed'])
    center=1121+327*W
    delta=dc[center];assert delta==(28,37,64,0)
    swapped={**dc,center:(64,37,28,0)}
    assert overlap(dc,swapped)==[613,1,0,0] and measures(swapped)==measures(dc)
    table_log.append(['peak_RB_swap','1 unequal signed','1 unequal signed'])
    table('faults.csv','case,expected,observed',table_log)
    listed([J/'negative.py',J/'common.py',J/'verify.py',J/'capture_inputs.sha256',J/'faults.csv'],'negative_inputs.sha256')
    print(len(table_log),'in-memory counterexamples detected, including stable wrong controls, 1 alpha byte and 1 signed channel permutation.')
if __name__=='__main__':test()
