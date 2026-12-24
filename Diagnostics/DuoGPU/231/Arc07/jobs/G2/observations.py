"""Join reviewed visual observations to strict per-id evidence. Descriptions are screen locations only."""
from initial import HOME,BATCHES
from validate import read
import csv
NOTES={
'001':'左下极靠左，斜城墙齿状边外的浅褐地面。单点蓝通道下降。',
'003':'右侧临水双塔中偏左一栋的青灰横窗带，局部亮点在 R 变暗。其他点散在多栋楼窗格、座舱右侧背景和近岸路面。',
'005':'尾翼左侧远岸楼群，红色竖条下方蓝灰窗墙交界，两点竖直相邻。',
'006':'尾翼右侧远岸双楼靠左楼体下部，深色横带上方灰蓝窗格。单点。',
'008':'机体左侧灰楼，亮色侧墙左邻的蓝灰小窗下缘。峰值所在簇有 123 点，局部亮暗纹理有变。',
'011':'左下货运区长仓与轨道之间、弯道左上浅褐色空地。六个散点中这里蓝通道增加两级。',
'013':'尾翼左上方、红灯下的高楼上部窗带。另有两处位于下方红瓦互遮的暗立面小窗附近。',
'017':'左翼上方浅灰高楼，右侧亮边内的青灰色窗，R 中小块变暗。左翼尖周围背景楼面和右侧街道另有散点。',
'019':'尾翼左上远岸青灰楼的下部窗带，位于白色岸路上方。另见体育场、草地、老城屋面与货场散点。',
'020':'左侧红褐高楼，较矮灰楼楼顶上方的蓝褐色窗格。4×3 包围框内八点，峰值处红减蓝增。',
'022':'沿岸横路上方、斜向暗色道路左侧的灰色阴面地面。单点绿减一级，未形成连贯的明暗边移动。',
'023':'绿顶钟塔右侧的老城暗色山墙，紧邻两处蓝灰小窗。两块分离的差点落在同一小范围。',
'026':'尾翼右侧、远岸细高楼下段，岸路上方的浅亮细节在 R 变暗。另见草地、穹顶及屋面散点。',
'027':'画面左部红褐高楼，橙色侧墙左边的青色窗格上部。最大连通块另在左侧阶梯状灰楼的宽窗内。',
'028':'画面右侧两栋浅灰近岸高楼之间的窄暗立面，亮色小窗旁三处不相连的差点。',
'095':'M2 第 5 帧。右翼尖右上方两栋高楼间的窄蓝灰立面，亮窗附近三处不相连的差点。',
'129':'M2 第 39 帧。画面左侧红褐楼窗内、较矮灰楼上方。4×3 包围框内八点，峰值处红增蓝减。'}
ADJ={'095':'evidence/094_095_096-LR-adjacent.png','129':'evidence/128_129_130-LR-adjacent.png'}
KCTX={
    '老城穹顶、远岸楼群与湖中倒影':(1,5,6,9,13,16,18,26),
    '山崖、林冠与机翼遮挡，水面不明显':(2,12,15,25,29),
    '水面波纹、沿岸高楼窗带与倒影':(3,4,8,14,28),
    '近岸高楼、地面长影与临水道路':(7,10,17,20,22,27,30),
    '货运区、老城投影与远湖':(11,19,21,23,24)}
def context(row):
    n=int(row['id'])
    if row['group']=='K':
        labels=[label for label,ids in KCTX.items() if n in ids]
        assert len(labels)==1
        return labels[0]
    if row['group'] in ('M1','M3'):
        return '老城屋面、穹顶与湖面倒影'
    if int(row['seq'])<=30: return '湖面波纹、倒影与滨水楼群'
    if int(row['seq'])<=45: return '临水道路、地面斜影与高楼窗格'
    return '近楼窗格、机体遮挡与楼间明暗'
def run():
    ordered=read('pixels.csv')
    census=read('validate.csv')
    detail={r['id']:r for r in read('evidence.csv')}
    water={r['id']:r for r in read('focus.csv') if r['screen_sample']=='water'}
    pre={f"{i:03d}" for group in BATCHES for i in group}
    assert list(detail)==list(NOTES)==list(water)
    assert len(ordered)==len(census)==270
    for row,cv in zip(ordered,census):
        t=row['id']
        assert t==cv['id'] and row['pixel_verdict']==cv['whole_RGBA_second_check']
        assert (t in NOTES)==bool(int(row['diff_pixels']))
        row.update(initial_view='是' if t in pre else '否',visual_context=context(row),
                   screen_observation=NOTES.get(t,'同号左右全幅 RGBA 相同。'),
                   full_preview=cv['full_pair_preview'],preview_grid_row=cv['row'],preview_grid_column=cv['column'],
                   cc8_count=detail.get(t,{}).get('cc8_count',0),cc8_largest=detail.get(t,{}).get('cc8_largest',0),
                   peak_cc8_size=detail.get(t,{}).get('cc8_at_peak',0),
                   L_crop=f'evidence/{t}-L-crop.png' if t in detail else '',
                   R_crop=f'evidence/{t}-R-crop.png' if t in detail else '',
                   locator=detail.get(t,{}).get('locator',''),full_mask=detail.get(t,{}).get('mask',''),
                   spatial_map=f'evidence/{t}-L-map.png' if t in detail else '',
                   water_roi_diff=water.get(t,{}).get('changed',''),
                   water_preview=water.get(t,{}).get('locator',''),water_preview_row=water.get(t,{}).get('row',''),
                   adjacent=ADJ.get(t,''),reflection_source='不可判',shadow_caster='不可判',occlusion_identity='不可判')
        for k in ('full_preview','L_crop','R_crop','locator','full_mask','spatial_map','water_preview','adjacent'):
            if row[k]: assert (HOME/row[k]).is_file(),(t,k)
    with (HOME/'review.csv').open('w',newline='') as f:
        wr=csv.DictWriter(f,fieldnames=ordered[0].keys())
        wr.writeheader()
        wr.writerows(ordered)
    print('review rows',len(ordered),'peak observations',len(NOTES))
if __name__=='__main__':run()
