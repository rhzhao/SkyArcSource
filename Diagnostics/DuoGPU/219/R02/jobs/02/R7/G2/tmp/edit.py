from pathlib import Path
p=Path('api.md')
s=p.read_text()
p.write_text('''# G2 R7 · Standard · 只读离线证据

公开 compare 入口不变。G2 唯一实现为本稿 hit_pair.py，版本与 SHA256SUMS 和 bounds.log 核对。保留七库原样透传、patch.apply 空列表与正式 A。所有诊断及 G 相关库均封存。本岗不再携带 G1 比较器副本或补丁。跨岗结果须绑定各作者实际版本，不能以同名文件或四平面代签。

## R7 约束

* 城市终胜 [FP32(0.11),1100) 米。飞机三实例的诊断收件范围为 [FP32(0.035),12600] 米，不套城市远界。地形已发且终胜仍为城市或飞机时，保留距离须严格大于 6 米。
* 已核实同坐标玻璃 D 且 accepted_city 后被地形覆盖时，地形返回须在 [6,1100) 米。仅 valid_surface、无城市或水面不能推导此界。原始地形本身允许 [6,12600] 米。此处仅做必要条件检查，不能代替原始查询区间证明。
* 五份来源已通过校验后，D 交叉核对失败会抛 ReceiverError，继承 ValueError。异常的 receipt 保留首个失败像素、原始位字、姿态标识与五个独立来源，release 永为 false。上游来源异常仍直接拒收。错误回执不授权推断设备故障。
* sh verify.sh 执行本目录静态及 CPU 夹具。python3 -B bounds_cases.py --against-r6 单独读取固定指纹父稿作对照。distance_cases.py 仅用 G2 自身的格式检查和五面判定重放旧矩阵。r5_parent_cases.log 与 r6_parent_cases.log 均为归档。rce_cases.rs 针对水面算术的越界对照不用于玻璃排除。

'''+s[s.index('## 接口'):])
p=Path('hit_pair.py')
s=p.read_text().replace('AIR_MIN_BITS = 0x3d0f5c29', 'AIR_MIN_BITS = 0x3d0f5c29')
s=s.replace("    return tag, weight\n", """        # Accepted city d < min(previous, reach) <= 1100. A later
        # terrain hit may exceed d at the short clamp, but even
        # max(d, 6.001f) is strictly below 1100. Only a glass D event
        # proves that the city actually won before terrain replaced it.
        if kind == 6 and flags['accepted_city'] and distance >= 1100.0:
            raise ValueError(f'pixel {pos}: terrain at or beyond 1100 m after accepted city')
    return tag, weight


class ReceiverError(ValueError):
    \"\"\"First D conflict after the five source records passed validation.\"\"\"
    def __init__(self, reason, pos, receiver, planes, expected, evidence):
        x, y = pos % expected['width'], pos // expected['width']
        bits, weight = PIXEL.unpack_from(receiver, pos * PIXEL.size)
        _, distance = PIXEL.unpack_from(planes['A-E'], pos * PIXEL.size)
        self.receipt = dict(status='INVALID_RECEIVER', release=False, reason=reason,
                            pixel=pos, x=x, y=y, d_bits=bits, weight_bits=weight,
                            distance_bits=distance, sources=evidence,
                            pose={k: expected[k] for k in ('snapshot','trace','build',
                                  'inputs_sha256','shot','serial','period','quality','nora')})
        super().__init__(f'{reason} (x={x}, y={y}, D={bits:#010x}, t={distance:#010x})')
""")
a=s.index('    sources = dict(records)')
b=s.index('    receipt = dict(status=',a)
evidence=s[a:b].replace("('run','library_sha256'", "('plane','variant','run','library_sha256'")
s=s[:a]+s[b:]
s=s.replace('    counts = Counter()',evidence+'    counts = Counter()')
s=s.replace("            tag, weight = _receiver_at(pos, receiver, kind, distance, expected['period'])","""            try:
                tag, weight = _receiver_at(pos, receiver, kind, distance, expected['period'])
            except ValueError as exc:
                raise ReceiverError(str(exc), pos, receiver, planes, expected, evidence) from exc""")
p.write_text(s)
p=Path('distance_cases.py')
s=p.read_text().replace('import pair_words\n','').replace("'pair_words.py',","").replace('pair_words.value(word(.11))', "struct.unpack('<f',struct.pack('<I',word(.11)))[0]")
i=s.index('    # G1 reads')
j=s.index('    return True',i)
s=s[:i]+"""    # Format gate only, using this author's actual implementation.
    try:
        kinds = list(hit_pair._kinds(case['planes'],case['expected']))
    except ValueError:
        return False
    assert kinds[-1] == (struct.unpack('<II',case['planes']['A-E'][-8:])[0] >> 24) & 15
"""+s[j:]
s=s.replace("for R6's independent E/C word check", "for the local E/C format gate").replace('R6 E/C+D','the current E/C+D gate').replace("'R6='+actual","'G2='+actual")
p.write_text(s)
p=Path('check.py')
s=p.read_text().replace('G2 R6','G2 R7')
s=s.replace("        scene = function(src,'scene_ray')","""        assert 'metal::max(rayBound, rayBias + 0.001f)' in function(src,'airHit')
        assert 'float span_2 = metal::min(center_4 + 15.0, best_1.d) - start_1;' in air
        assert 'if (span_2 <= 0.035)' in air
        assert 'best_2 = _e110;' in function(src,'flying')
        assert 'metal::max(rayBound_4, rayBias_4 + 0.001f)' in function(src,'reliefHit')
        scene = function(src,'scene_ray')
        assert 'Bounce hit_3 = Bounce {12600.0,' in scene
        assert 'float limit_6 = metal::min(reach_5, _e41);' in scene
        assert 'hit_3 = Bounce {_e43.d,' in scene and 'float _e70 = hit_3.d;' in scene""")
p.write_text(s)
p=Path('verify.sh')
p.write_text(s:=p.read_text().replace('python3 -B distance_cases.py > distance.log','python3 -B distance_cases.py > distance.log\npython3 -B bounds_cases.py > bounds.log').replace('distance.log cases.log','distance.log bounds.log cases.log'))
