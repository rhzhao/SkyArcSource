import csv
R="/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/images/b221/splitG.csv"
rows=list(csv.reader(open(R)));print(len(rows),rows[0]);[print(r) for r in rows[1:4]]
