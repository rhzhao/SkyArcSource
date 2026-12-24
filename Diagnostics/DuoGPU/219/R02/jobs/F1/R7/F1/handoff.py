"""R7 traceability. Parent text read-only. All emitted data stays in this folder."""
from collections import Counter,defaultdict
from pathlib import Path
from assemble import D,P,PARENT,ROOT,digest,rows,table,write,frozen,patchfile

E=ROOT/'evidence'
def inventory():
    assets=E/'inherited'
    lights=rows(assets/'lights.csv')
    streams=rows(assets/'light_sources.csv')
    by_key=defaultdict(list)
    for x in lights:by_key[x['source'],x['stream']].append(x)
    assert len(streams)==len(by_key)==18
    for r in streams:
        data=by_key.pop((r['source'],r['stream']))
        assert [int(x['local_0']) for x in data]==list(range(int(r['count'])))
        assert digest(b''.join(bytes.fromhex(x['raw_le']) for x in data))==r['payload_sha256']
    assert not by_key
    for name,n in [('lamps',1784),('lights',103)]:
        assert [int(x['global_0']) for x in lights if x['stream']==name]==list(range(n))
    assert sum(len(x['grid_cells_0'].split()) for x in lights)==7935
    assert len(rows(assets/'fixtures.csv'))==1110
    models=Counter(x['model'] for x in rows(assets/'parked_lights.csv'))
    parked=rows(assets/'parked_instances.csv')
    assert len(parked)==22 and sum(models[x['model']] for x in parked)==3360
    pages=rows(ROOT/'history/R6/evidence/page_totals.csv')
    assert len(pages)==22 and sum(int(r['tiles']) for r in pages)==455
    assert sum(int(r['short_triangles']) for r in pages)==4021377
    old=rows(assets/'b219.csv')
    assert len(old)==20 and [sum(int(x['beyond']) for x in old if x['arm']==k and x['period']==p)
                            for k in ('FS','F') for p in ('0','1')]==[0,0,205,14]
    assert max(int(x['peak']) for x in old)==5
    print('PASS archived 18 streams, 1784 lights in 7935 cell associations, 103 beacons, 1110 sites and 22 parked models / 3360 vertices.')
    print('PASS old 219 image table retained, FS 0/0, F 205/14, peak 5. No R7 capture.')
    light=rows(P/'lighting.csv')
    assert len(light)==20
    for x in light:
        x['verification']=x['verification'].replace('R6运行时未验','R7沿用静态证据，运行未验')
    write(ROOT/'lighting.csv',table(' '.join(light[0]),[tuple(x.values()) for x in light]))
    costs=rows(P/'costs.csv')
    write(ROOT/'costs.csv',table(' '.join(costs[0]),[tuple(x.values()) for x in costs if x['family'] not in ('material','zero')]))
    assert len(rows(ROOT/'costs.csv'))==120

def impact():
    old=rows(P/'impact.csv')
    assert len(old)==51
    prior=[]
    for r in old:
        # Old paths intentionally resolve into the frozen snapshot, never
        # into the new checkout or an unrelated copy with a similar name.
        r['evidence']=' + '.join(str(P/name) for name in r['evidence'].split(' + '))
        state='R6历史，不授权'
        if r['change'] in ('JF1-R4-01a','JF1-R4-01b'):state='R6隔离'
        if r['change'] in ('JF1-R4-03a','JF1-R4-03b'):state='R6停止'
        prior.append((*r.values(),state))
    fresh=[
      ('NF1-R6-01','普通库、夜路及伴随','material 与 zero 的三模式五库','旧两键无合法选路','从选择表移除，material 仅隔离原文','任何时段与设备保持 A，不重用旧许可','evidence/retired.csv + selection.csv','无新包接线','F1/C03/M1','裁停'),
      ('NF1-R6-02','飞机树影和城市命中','原 town_sun 及求交后乘积','正零守卫不减少光追','不再输出 zero，保留全部衰减','飞机、树、太阳或城市改动时沿原帧求值','history/R6/evidence/zero_edges.csv + evidence/retired.csv','不作求交前省算推断','F1','停止'),
      ('NF1-R6-03a','进程普通库与伴随','普通六库和主图三种旁路','缺行、错配或失败可能阻断启动','只安装完整 A 身份，伴随任一失败全部槽为空','普通封印、来源、编译与实际选择不合则拒收','jf1_route.rs + evidence/host.log','真实设备创建、I2 实选和 C03 回读','F1/C03/I2','CPU'),
      ('NF1-R6-03b','发布、绘制和回执','22 页，14 项全景依赖','重试、撤销和晚到结果','同代最多一轮，世界或表换代重新申请','主镜、命中表及缓冲必须同代，失效回完整 A','jf1_caps.rs + route_check.rs + evidence/generations.csv','C05 可信单调版本、真实上传与并发回收','F1/C05/C03','CPU'),
      ('NF1-R6-04','3.5 主图标签','47、49、51、52、53 与五个静态调用点','布尔值可能跨求交活跃','仅统计声明到消费，不改分类位置','换源码重算跨度，面数不作屏占率','evidence/lifetime.csv + history/R6/evidence/material_by_region.csv','寄存器、分歧、像素','F1/M5','隔离'),
      ('NF1-R6-05','五库与写出','20 个历史激活组','放行相同仍有错误项差集','同时核原消息多重集、函数、类别、来源、写出','任一不符拒收，不改门禁工具','evidence/gate_difference.csv + evidence/gate_summary.csv','独立公共工具归 M1','F1/M1','拒收'),
      ('JF1-R6-01a','屋面、墙体、玻璃日照及反射接收者','06 区 k0 与 k61 等受光 3.5 主图','晴空第三噪声仍可跨阈值','保留三次显式采样，风和太阳原序','纹理、子资源、采样器、上传、坐标或算术条件未知则不短路','evidence/bindings.csv + evidence/cloud_sequences.csv + evidence/cloud_counterexamples.csv','真实纹理、低太阳、快算、同图和全组发射','F1/M5/C03/C05','CPU反例'),
      ('JF1-R6-01b','日昏、阴影和干湿镜','太阳投影、风切变、漂移、视点及气候','端点、时段或取样坐标漂移','每视图保留原风场、投影和全部命中','任意输入改变即重算，禁止复用其他视图或上一帧','evidence/cloud_projection.csv + evidence/cloud_edges.csv','快算钳位、连续太阳和运动边缘','F1/Q','CPU反例'),
      ('JF1-R6-02a','地砖道路的接触阴影','06 区 k46、48 与 24–28，仅 x 消费者','后盒可能更暗或改变另两通道','原序扫描、排屏、保留淡出和全通道','盒、地高、路面位置或材质换代重新求值','evidence/box_lengths.csv + evidence/box_counterexamples.csv','真实列表、占比、等待及早退分歧','F1/M5','CPU反例'),
      ('JF1-R6-02b','跨格楼体、遮阳屏和灯格','旧新及扫过区、7 米接触邻域、35 米灯域和关联反射','过期尾盒、灯数小数位、边界取整','重建格头、完整范围、灯、命中表及 AS，同代后才发布','缺合法表或持有时保留上一完整快照，未知范围扩大到全区','evidence/box_rejections.csv + evidence/inherited/lights.csv + evidence/bindings.csv','大世界边界、上传、回滚与真实并发','F1/C03/C05','CPU反例')]
    for row in prior+fresh:
        assert len(row)==10
        for path in row[6].split(' + '):
            assert (ROOT/path).is_file(),path
    write(ROOT/'impact.csv',table(' '.join(old[0])+' state',prior+fresh))
    print('PASS 51 frozen records + 10 R7 decisions, all evidence links checked, 20 light families')

def transitions():
    log=(E/'host.log').read_text().splitlines()
    assert '24 isolated startup cases' in log[-1]
    items=[]
    for i,kind in enumerate(('absent','partial','wrong_mode_row','wrong_library_row','late_failure',
                             'revoke','overtaken','ordinary_drift','preempt_request'),15):
        line,=[x for x in log if x.startswith('case '+str(i)+' ')]
        assert 'PASS' in line
        if i==22:
            assert 'integrity drift' in line
            items.append((i,kind,'reject','reject','reject','NA',line))
        else:
            assert 'A unchanged, stale refused' in line
            items.append((i,kind,'A' if i!=23 else 'old invalidated','newer won' if i==21 else 'retry',
                          'available',line.split('retry ')[1].split()[0],line))
    write(E/'generations.csv',table('case fault first_7_23 next_7_24 next_8_25 retry_count raw',items))

def main():
    if not __debug__:raise SystemExit('assertions required')
    refs=frozen(P,PARENT)
    assert len(refs)==337
    for name in ('host.py','caps_check.rs','page/pairs.csv','jf1_patch.py','edits.py'):
        assert digest((ROOT/name).read_bytes())==refs[name]
    inventory()
    transitions()
    impact()
    patchfile('minimal.patch',['jf1_route.rs','jf1_caps.rs'])
    patchfile('cpu.patch',['route_check.rs','host_check.py','assemble.py','audit.py','counterexamples.py','handoff.py'])
    patchfile('selection.diff',['selection.csv','sources.sha256'])
    print('PASS replay of minimal.patch, cpu.patch and retirement diff against the pinned R6 parent')

if __name__=='__main__':main()
