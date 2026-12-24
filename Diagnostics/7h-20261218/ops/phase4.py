from schedule import root,flight,counts
def legs(start,stop):
    return ','.join(f'{i:02}' for i in range(start,stop+1))
def task(name,mode,shots,arms,extra):
    return f'{name} {mode} {shots} {arms} {extra}\n'
# Extra capture area of the first round, separate from all timing.
new=['night14 photos '+legs(43,56)+' AANA --series 4\n','after14 photos '+legs(29,42)+' AABA --series 3\n']
path=root/'sh1.jobs'
raw=path.read_text();assert 'night14' not in raw
path.write_text(''.join(new)+raw)
with (root/'cache.jobs').open('x') as f:
    print('nightM photos 48,49,54 AANNA --series 11',file=f)
    print('afterM photos 34,35,39 AABBA --series 7',file=f)
    for k in range(1,7):
        flight(f,'nightCross',k,'48,49,54,53','AN','3.4')
        flight(f,'afterCross',k,'34,35,39','AB','3.4')
    for k in range(1,5):
        flight(f,'nightCoast',k,'45,51,52,55','AN','2.8')
        flight(f,'afterCoast',k,'31,37,38,41','AB','2.8')
with (root/'final.jobs').open('x') as f:
    for k in range(1,4):
        flight(f,'recall',k,'06,07,20,21','AD','3.5')
        flight(f,'recallNight',k,'48,49,54','AN','3.5')
