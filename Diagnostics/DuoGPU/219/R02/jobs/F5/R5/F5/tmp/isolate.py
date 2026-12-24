from pathlib import Path as P
p=P('patch.py');s=p.read_text()
trial=s[s.index('# Match both producers'):s.index('ARMS = ')]
s=s[:s.index('# Match both producers')]+s[s.index('ARMS = '):]
s=s.replace(",'stream':transform_stream",'').replace('F5 R5.','F5 R5.')
p.write_text(s)
p=P('stream_check.py')
s=p.read_text().replace('from verify import HERE', 'from patch import _mask,_one,_active,_function,_body,_replace,_insert,BRANCHES\nfrom verify import HERE')
s=s.replace('RESOURCES =',trial.replace('transform_stream','_rejected_trial')+'RESOURCES =').replace('patch.transform_stream(src,mode)','_rejected_trial(src,mode)')
s=s.replace("        compile_cpu(unit,'stream',fast)",'''        try:
            compile_cpu(unit,'stream',fast)
        except AssertionError as e:
            if not fast or str(e)!='CPU divergence 1':
                raise
            print('REJECTED stream-on: CPU divergence. No assembly entry.',flush=True)
        else:
            if fast:
                raise AssertionError('O2 negative did not reproduce on this compiler')''')
s=s.replace('        candidate.compare(reference,events);', '        candidate.compare(reference,events);')
s=s.replace("    code=run=''",'''    unit=unit.replace('        candidate.compare(reference,events);',r"""        auto before=candidate.diffs;
        candidate.compare(reference,events);
        if(!before && candidate.diffs) std::printf("first divergent sample=%d matchedPair=%d flow=%g\\n",i,int(match),flow);""")
    code=run='' ''')
p.write_text(s)
p=P('verify.py');s=p.read_text();i=s.index("                elif arm=='stream':");j=s.index('                else:',i);p.write_text(s[:i]+s[j:])
p=P('assembly_check.py');s=p.read_text().replace("['light','winner','interleave','defer_air']","['light','winner','interleave','defer_air','stream','neighbour']")
p.write_text(s)
p=P('compare_m3.py');p.write_text(p.read_text().replace('four F5 arms','three F5 arms'))
p=P('api.md');s=p.read_text();i=s.index('新 transform_stream');j=s.index('各自从');s=s[:i]+'''off 返回原文，split 只拆接口，on 只改一组。stream 的 O2 负控有位差，已撤回，只有离线 stream_check.py 内存对照，apply 拒绝该键。

三项'''+s[j:];p.write_text(s)
