import csv
rows=[]
def grp(i,pair,rep,order,vals,therm=("nominal",)*4):
    for s,(v,x,t) in enumerate(zip(order,vals,therm)):
        for f,d in enumerate((-0.1,0,0.1)):   # median of slot == x
            rows.append([i,pair,rep,s,v,f,t,round(x+d,4),1.0,100])
# id 06: AA noise 0.1,0.2,0.15 -> noise 0.2
grp("06","AA",0,"AAAA",[10,10.1,9.9,10])      # gain 0
grp("06","AA",1,"AAAA",[10,9.9,9.9,10.2])     # base 10.1 cand 9.9 gain .2
grp("06","AA",2,"AAAA",[10,10.05,10.15,10])   # gain -.1
grp("06","AA",3,"AAAA",[10,10,10,11.5])       # drift 15% invalid
# AN passes: gains 1.0, 0.5(BAAB), 0.8 -> median 0.8
grp("06","AN",0,"ANNA",[10,9,9,10])
grp("06","AN",1,"NAAN",[9.5,10,10,9.5])
grp("06","AN",2,"ANNA",[10,9.2,9.2,10])
# AC mixed direction
grp("06","AC",0,"ACCA",[10,9,9,10])
grp("06","AC",1,"ACCA",[10,10.5,10.5,10])
grp("06","AC",2,"CAAC",[9,10,10,9])
# AB small gain below noise: .1 each
for r in range(3): grp("06","AB",r,"ABBA",[10,9.9,9.9,10])
# AB thermal mixed rep 3
grp("06","AB",3,"ABBA",[10,9,9,10],("nominal","fair","fair","nominal"))
# id 41: only 2 AA -> fail; bad order group
grp("41","AA",0,"AAAA",[5,5,5,5]); grp("41","AA",1,"AAAA",[5,5,5,5])
for r in range(3): grp("41","AN",r,"ANNA",[5,4,4,5])
grp("41","AN",3,"ANAN",[5,4,5,4])
with open("in.csv","w",newline="") as f:
    w=csv.writer(f); w.writerow("id,pair,rep,slot,variant,frame,thermal,gpu_ms,cpu_ms,bytes".split(",")); w.writerows(rows)
