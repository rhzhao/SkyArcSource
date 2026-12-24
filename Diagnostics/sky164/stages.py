import sys,statistics as st,csv
for file in sys.argv[1:]:
 rows=list(csv.reader(open(file)));print(file)
 for n in sorted(set(r[0] for r in rows)):
  d=[r for r in rows if r[0]==n and int(r[1])>60]
  if not d:continue
  print(n,'CPU',round(st.median(float(r[7]) for r in d),3),' | '.join(k[:5]+' '+ '/'.join(str(round(st.median(float(r[i]) for r in d if r[2]==k),3)) for i in [3,4,5,6]) for k in dict.fromkeys(r[2] for r in d)))
