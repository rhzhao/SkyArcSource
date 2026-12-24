"""One requested ABBA only. Refuse if a displaced photo is newer than the latest receipt."""
from group import *
if __name__=='__main__':
    tag,k,p,*a=sys.argv[1:]
    require((P/f'R{k}'/'screen.json').is_file(),'finish screen before real flight')
    replaced=max([when(f)for f in P.glob('R*/rejected/*/after.json')]+[0])
    require(last_stamp()>=replaced or time.time()>=replaced+180.1,'latest moved trial needs cooling')
    require(not (P/'STOP').exists()and not (P/'device/CRITICAL').exists(),'stopped')
    run(tag,int(k),int(p),a)
