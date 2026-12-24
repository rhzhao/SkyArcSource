from pathlib import Path
p=Path('reports/isolation172/tools/images.py')
s=p.read_text()
s=s.replace("            assert tunings[0]=='A' and len(fs)*len(tunings)==len(rows)", """            final=max(tunings)
            assert tunings[0]==tunings[final]=='A' and len(fs)*len(tunings)==len(rows)""")
s=s.replace("""                a=pixels(f)
                mask=edges(a)
                log(f,shot,sequence,'A')
                for slot,arm in sorted(tunings.items()):
                    if slot==0:continue
                    tag=arm if arm!='A' else 'return'
                    target=d/f'{shot}-{slot:02d}-{arm}-{k:02d}.png'""","""                # Only the last A is guaranteed to follow an identical, warm route.
                # Preserve the first versus last A as an independent cold-start check.
                f=d/f'{shot}-{final:02d}-A-{k:02d}.png'
                a=pixels(f)
                mask=edges(a)
                log(f,shot,sequence,'A')
                for slot,arm in sorted(tunings.items()):
                    if slot==final:continue
                    tag=arm if arm!='A' else 'initial'
                    target=d/f'{shot}-{slot:02d}-{arm}-{k:02d}.png'""")
p.write_text(s)
p=Path('reports/isolation172/tools/view.html')
s=p.read_text().replace("cold:'首次 A',return:","cold:'首次 A',initial:'开场 A',return:").replace("return:'返回 A',cold:'首帧 A'", "return:'返回 A',cold:'首帧 A',initial:'开场 A'").replace("动图组按同一时刻配对", "移动组左图取末轮 A，按同一时刻配对")
s=s.replace("el('series').value='pic';update()};el('thermal')","el('series').value='pic';update()};el('thermal')")
p.write_text(s)
p=Path('reports/isolation172/METHOD.md')
p.write_text(p.read_text().replace("运动试验按相同路径、时间号配对，每次推进约 1/45 秒。","运动试验按相同路径、时间号配对，每次推进约 1/45 秒。第一组 35 号开场 A 与末轮 A 首帧存在差异，独立静帧基线支持末轮 A。统一取末轮 A 作为运动参考，开场 A 记为 initial，保留首帧影响的单独对照。"))
