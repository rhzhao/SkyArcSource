from pathlib import Path
import shutil,re,sys
src=Path('reports/world138/north')
dest=src.parent/'Velnar'
dest.mkdir(exist_ok=True)
for f in ('history.md','plan.json'):shutil.copyfile(Path(__file__).parent/'edit'/f,dest/f)
for f in ['riverside.md']:shutil.copyfile(src/f,dest/f)
shutil.copytree(src/'reader',dest/'reader',dirs_exist_ok=True,ignore=shutil.ignore_patterns('__pycache__'))
d=(src/'draw.py').read_text()
d=re.sub('^NORTH_DIR = .*$','NORTH_DIR = SCRIPT_DIR / "terrain" if (SCRIPT_DIR / "terrain").exists() else SCRIPT_DIR.parents[2] / ".local/north138"',d,flags=re.MULTILINE)
for old,new in [('全境同框舆图（1:16m网格）','全境图 · 49.15 公里'),('极北史图志','北境一千五百年'),('全境演进与无油能源动因','聚落、交通和生产'),('科瓦河口城区局部放大图（5.92km）','科瓦河口与市中心 · 5.92 公里'),('规则基准：高纬低雪线 · 西连大陆无西海 · 从未开发石油','高纬度 · 低雪线 · 西部大陆延伸至图外 · 从未开发石油'),('机场岛规则：第01–13期中央为-24m水下暗滩，第14期填海成岛','第 1491–1500 年，内海中央首次填海建成机场。'),('真实河道依据：north138/river.csv（S形河弯两岸为最早定居点）','科瓦河两岸是最早的定居点。河道依照游戏地形绘制。'),('底图数据：north138/{base, modern, water} 3073×3073 (16m/px)','SkyArc  138    /    16 米网格    /    架空历史推演'),('optimize=True','compress_level=4'),('wrap_cn(draw, "• " + b, f_body, cw)','wrap_cn(draw, "• " + b, f_body, cw-16)')]:d=d.replace(old,new)
(dest/'draw.py').write_text(d)
