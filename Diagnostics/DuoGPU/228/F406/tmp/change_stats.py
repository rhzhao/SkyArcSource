from pathlib import Path
p=Path('corroborate.py')
s=p.read_text().replace("    gaps=history([x['tag']for x in data['blocks']])","""    from disposition import excluded,coverage
    from image_review import check
    tags=[x['tag']for x in data['blocks']]
    stage=max(b['stage'] for b in data['blocks'])
    discarded=excluded(stage)
    require(discarded==data['excluded'] and coverage(stage,tags,discarded)==(data['kept_captures'],data['excluded_captures']),'exclusion list')
    masks=[v for k in range(4,stage+1) for v in check(k)]
    require(masks==data['pixels'],'pixel mask totals')
    gaps=history(tags)
    def normalized(items):
        return [{k:str(v) if v is not None else '' for k,v in t.items()} for t in items]
    require(normalized(masks)==csv_in('sameness') and normalized(discarded)==csv_in('excluded') and normalized(gaps)==csv_in('cooldowns') and data['gaps']==gaps,'summary files')""")
s=s.replace("""            if k in ['uploads','charged_bytes']or block['kind']=='same_code':require(val['better'] is None and val['relative']is None,'interpretation')""","""            close(abs(x-y),val['abs_delta'])
            if x:close(abs((y-x)/x)*100,val['abs_relative'])
            else:require(val['abs_relative'] is None,'zero ref')
            if k in ['uploads','charged_bytes'] or block['kind']=='same_code':
                require(val['better'] is None and val['relative']is None,'interpretation')
            else:
                require(k in ('town_gpu','dome_gpu','east_gpu','dome_equal','east_equal','p95_ms','p99_ms','longest_ms','gpu_p50_ms','fps','town_fps','worst'),'unknown metric')
                net=(y-x) if k in ('fps','town_fps','worst') else (x-y)
                close(net,val['better'])
                if x:close(net*100/x,val['relative'])
                else:require(val['relative'] is None,'zero baseline')
            require(q['kind']==block['kind'] and [float(z) for z in q['values_control'].split()]==val['left'] and [float(z) for z in q['values_candidate'].split()]==val['right'],'input labels')""")
p.write_text(s)
