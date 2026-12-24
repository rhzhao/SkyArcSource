from schedule import root, flight, counts
def same(f,tag,k,scene,arms,sec='2.7'):
    counts(f,tag,k,scene,arms)
    flight(f,tag,k,scene,arms,sec)
with (root/'resFocus.jobs').open('x') as f:
    for k in [9,10,11,12]:
        flight(f,'res',k,'34,48','AG','2.8')
    print('res34G photos 34,48 AAGA --series 10',file=f)
with (root/'sh1.jobs').open('x') as f:
    print('cloudPics photos 09,23,51 AARWA --series 4',file=f)
    print('slopePics photos 01,09,10,11,23,25 AAUIA --series 3',file=f)
    for k in range(1,7):
        same(f,'cloud',k,'09,23,51','ARW')
        same(f,'slope',k,'09,23,11,25','AUI')
    for k in range(1,5):
        counts(f,'snow',k,'01,10','AUI')
        flight(f,'snow',k,'01,10','AUI')
    for k in range(7,11):
        flight(f,'cloud',k,'09,23,51','A')
        flight(f,'slope',k,'09,23,11,25','A')
with (root/'sh2.jobs').open('x') as f:
    print('vaporPics photos 14,28,42,56 AAVA --series 7',file=f)
    print('sonicPics photos 14,28 AADKA --series 6',file=f)
    print('foldPics photos 03,06,07,11,17,20,21,25 AADPA --series 3',file=f)
    for k in range(1,7):
        same(f,'vapor',k,'14,28,42,56','AVQ','2.6')
        same(f,'sonic',k,'14,28','ADK','2.6')
        same(f,'rise',k,'03,17,07,21','ADP','2.6')
    for k in range(7,11):
        flight(f,'vapor',k,'14,28,42,56','AV','2.6')
        flight(f,'rise',k,'03,17,07,21','AD','2.6')
with (root/'sh3.jobs').open('x') as f:
    print('cityD photos 06,07,20,21 AADPA --series 9',file=f)
    for k in range(1,7):
        same(f,'city',k,'06,20,07,21','ADP','3.3')
        same(f,'coast',k,'11,25,03,17','ADP','3.3')
    for k in range(7,11):
        flight(f,'city',k,'06,20,07,21','AD','3.3')
with (root/'land.jobs').open('x') as f:
    print('farPics photos 11,25 AA78DA --series 9',file=f)
    print('farControl photos 39,53 AAZA --series 6',file=f)
    for k in range(1,7):
        same(f,'far',k,'11,25','A78D','2.7')
        same(f,'farControl',k,'39,53','AZ','2.7')
    for k in range(7,11):
        flight(f,'far',k,'11,25','A78D','2.7')
