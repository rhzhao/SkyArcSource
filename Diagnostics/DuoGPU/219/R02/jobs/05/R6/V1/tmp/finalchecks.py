from pathlib import Path
p=Path("check_joint.py")
s=p.read_text().replace("    assert 'v3_vb.rs' not in out", """    if c03_path!=C03:
        ordered(out['pipeline.rs'],'let mut p = Self::picked(lib, a,','p.seq219 = super::lab218::next_programs_seq();',
                'p.gen219 = super::lab218::build_gen();','Ok(p)')
        ordered(out['scene.rs'],'self.experiment218.seq = pipes.seq219;',
                'self.experiment218.gen = pipes.gen219;','super::lab218::note_use(&self.experiment218);')
        assert 'unexpected.is_empty()' in out['lab218.rs']
        print('R6 program generation assignments and use-site records retained, no inference from request')
    assert 'v3_vb.rs' not in out""")
p.write_text(s)
p=Path('check_collect.py')
s=p.read_text().replace("    i2next=runpy.run_path(str(D/'jobs/01/R6/I2/ledger_guard.py'))", """    i2next=runpy.run_path(str(D/'jobs/01/R6/I2/ledger_guard.py'))
    next_transform=runpy.run_path(str(D/'jobs/01/R6/I2/ledger_patch.py'))['after_flush']
    for rev in (5,6):
        guarded=next_transform(forward,c03=rev)
        reject(collector.after_flush,guarded,c03=rev)
        reject(next_transform,collector.after_flush(forward,c03=rev),c03=rev)
    print('I2 R6 and V1 guarded collectors reject stacking in either order')""")
s=s.replace("    for make in (collector.after_flush,peer['after_flush']):","    for make in (collector.after_flush,peer['after_flush'],next_transform):").replace('Both injected hosts pin','Three injected hosts pin')
p.write_text(s)
p=Path('pin.py')
s=p.read_text().replace("('api.md','ledger_guard.py','ledger_patch.py')","('api.md','patch.py','ledger_guard.py','ledger_patch.py')").replace("('c04b219.rs','c04mirror219.rs')","('c04b219.rs','c04mirror219.rs','c04oblique219.rs')").replace("for n in ('patch.py','v219.rs','c04b219.rs'):","for n in ('patch.py','v219.rs','c04b219.rs','collector.py'):").replace("                assert records[HERE.parent/'V2/cohort/V1'/n]==sha(HERE/n)","""                copy=HERE.parent/'V2/cohort/V1'/n
                assert records[copy]==sha(copy)==sha(HERE/n)""")
p.write_text(s)
p=Path('impact.csv')
s=p.read_text().replace('同趟同臂与同一页代才封账。零提交或缺终态拒收。临时文件按原文件身份处理','同趟同臂同档同时段同页代。要求 690 次回调和 V219 及 Duo219 双终态。漏回调或丢尾即停止该组合').replace('evidence/cpu.log 与 collect.log','evidence/cpu.log 与 evidence/collect.log')
s+='''登记与归档,启动参数与错误回调以及晚到登记,C03 版次与 schema 及生成印记必须相符。任一错配拒收。离线文件只能复查顺序,evidence/registry.log 与 evidence/archive.csv,实机到达时刻与断电及跨进程持久性,C03/I2/V1/V3
实际程序代号,编译成功和使用切换,程序序号与构建代号须取自使用点。不得充作世界或上传代号,evidence/joint.log,旧 G1 与 R6 C03 原样不兼容。未验实际编译和安装,C03/G1/I2
镜像斜轴与属性,横滚空角和缝边异属性,C04 独立模型不接 V1。原角序原字节和完整镜像仍在。近面等深涉水及页 3 不扩权,mirror/mirror_parent.rs,实际覆深与 BGRA 及逐样本命中未验,C04/V1/V3
'''
p.write_text(s)
