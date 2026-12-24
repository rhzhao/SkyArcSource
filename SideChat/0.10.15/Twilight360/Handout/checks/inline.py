from pathlib import Path
p=Path('SkyArc-Twilight360.html')
s=p.read_text().replace('<details id="plates">','<details id="plates" open>').replace('</style>',"""
:root, body, main {background:transparent;color:var(--foreground);font-family:var(--font-sans);color-scheme:normal}
#stage{border-radius:var(--radius)}
#tools{padding:15px 0 0;color:var(--foreground)}
#tools button{background:var(--secondary);color:var(--secondary-foreground)}
#tools button:hover{background:var(--accent);color:var(--accent-foreground)}
#tools button[aria-pressed=true]{background:var(--primary);color:var(--primary-foreground)}
#tools #save{border-color:var(--border)}
#tools .ins,#tools label,#tools .note,#tools #tag{color:var(--muted-foreground)}
#tools b,#tools output{color:var(--foreground)}
#tools details{border-color:var(--border);background:var(--card);color:var(--card-foreground);border-radius:var(--radius)}
#tools figure{background:var(--secondary);color:var(--secondary-foreground);border-radius:var(--radius)}
input[type=range]{background:linear-gradient(to right,var(--primary) 0 var(--pct),var(--border) var(--pct) 100%)}
input[type=range]::-webkit-slider-thumb{background:var(--primary);box-shadow:0 0 0 4px var(--secondary)}
@media(max-width:600px){#tools .grid figcaption{font-size:10px;text-align:center}}
</style>""")
Path('checks/inline.html').write_text(s)
