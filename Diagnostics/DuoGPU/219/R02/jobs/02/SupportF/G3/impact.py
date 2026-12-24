"""Print a source-witness checklist from the exact F1 intake. No runtime coverage inference."""
import csv
import io
from pathlib import Path
import sys

from check import HERE, LOCK, P, R, digest, manifest, must, read


def main():
    expected = manifest(R/'input.sha256', LOCK)
    new_key = 'G3Scalar/' + digest(read(HERE/'variants.sha256'))[:16]
    writer = csv.writer(sys.stdout, lineterminator='\n')
    writer.writerow(('change_id', 'object_or_receiver', 'prior', 'next', 'scope', 'period', 'quality',
                     'effect', 'action_or_reuse', 'invalidation', 'evidence', 'pending', 'owner'))
    def inputs(name):
        src = read(P/name)
        must(digest(src) == expected['F1/'+name], name)
        return csv.DictReader(io.StringIO(src))

    def put(key, obj, scope, effect, action, stale, source, pending, owner):
        writer.writerow(('G3S-'+key, obj, 'F/'+LOCK[:16], new_key, scope,
                         '黄昏主窗 白天独立 暮夜抽查', 'Standard 均衡与原生分列',
                         effect, action, stale, source, '未验 '+pending, 'G3→'+owner))

    for row in inputs('impact.csv'):
        key = row['change']
        if key == 'F1-R2-01':
            continue
        # Reuse the source witnesses, not the assumptions about the optional short page.
        if key.startswith('JF1-'):
            continue
        action = '紧凑主图与干镜分别算原材质 仅按完成位送回原RGB'
        if key == 'F1-R2-16':
            action = '混合页不改 交界两侧与紧凑页同代核对'
        elif key == 'F1-R2-17':
            action = '仅干镜共用源码 各自视锥求值 湿镜裁切和混合镜保留原入口'
        elif int(key[-2:]) >= 18:
            action = '所有源与接收者按原序独立重算 不共用亮度或可见性'
        put(key, row['object_or_receiver'], row['source_key_or_region'], row['effect'], action,
            row['validity_and_invalidation'], 'F1/impact.csv '+key+' + evidence/exits.csv',
            row['pending'], row['owner'])

    for row in inputs('lighting.csv'):
        key = row['id']
        put(key, row['family'], row['scope_and_key'], '光源及直接与间接受光',
            '保留原调用、采样与同帧叠加 无新增光源实现', row['update_or_reuse'],
            'F1/lighting.csv '+key+' + evidence/tokens.csv', '动态变化与图像', 'F1/C03/主线程')

    for key, name, region, action, invalidate in (
        ('01', '移除或跨区重建画外楼', '原址 新址 扫过区 新显背景及受影反射面',
         '材质与几何实例及命中表同步提交 逐视图核对', '删除保留旧界 变形重建底层 实例变换更新顶层'),
        ('02', '共享材质和透明度', '全部引用及邻接间接光和镜像',
         '按版本重算材质及颜色表 透明测试改变复核几何可见性', '贴图编码UV或材质改变即失效'),
        ('03', '太阳转向和树动', '新旧光锥 低仰角坡地及邻区',
         '按实际方向重评山影楼影树影与软边', '方向地形树姿态或投影接收者变化'),
        ('04', '车机和多光源', '相机外射线可达区及所有受光面',
         '当前姿态逐灯求值 反射逐视图更新', '新增移动熄灭闪烁 时间天气或遮挡变化'),
        ('05', '撤销与迟到回写', '主图 阴影 镜像 硬件RT与在途资源',
         '变更升代 过期丢弃 缺完整组保留上一完整场景', '代号或绑定不符拒收 最后引用结束后回收'),
        ('06', '地图切入与恢复', '交互预览 静止视图与可见变更',
         '沿用原补帧与停绘策略', '视区相关变化才唤醒'),
        ('07', '管线切换与撤回', '五库及所有引用视图',
         '按库散列重建相关程序 公共绑定不变', '来源或同图缺证回A 不复用旧PSO或跨帧颜色'),
    ):
        put('D'+key, name, region, '同代发布与恢复', action, invalidate, 'report.md + variants.sha256',
            '全重算 动态 回切 稳定帧与错误恢复', 'F1/C03/主线程')

    seen = {}
    for row in inputs('evidence/face_inventory.csv'):
        for where, col in [('原包','witness_0'), ('港铁','gate_witness_0'), ('穹顶','dome_witness_0')]:
            if not row[col]:
                continue
            obj = Path(row['source']).stem+'#'+row[col]
            if obj not in seen:
                seen[obj] = (row, [])
            prior, zones = seen[obj]
            must(prior['k'] == row['k'] and prior['sha256'] == row['sha256'], 'witness collision')
            zones.append(where)
    for obj, (row, zones) in seen.items():
        put('W'+obj, obj+' k'+row['k'], '/'.join(zones)+' '+row['source']+' '+row['sha256'],
            '紧凑立面源面候选 主图及干镜', '原法线 足迹 阴影和材质 独立完整色或反照率',
            '材质 视点 光照 邻接遮挡或几何改变逐视图重算',
            'F1/evidence/face_inventory.csv + evidence/exits.csv',
            '运行时ID 包围盒 可见性 命中与画面', 'F1/M5/Q')


if __name__ == '__main__':
    main()
