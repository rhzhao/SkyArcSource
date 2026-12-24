#!/usr/bin/env python3
"""
Generate plan.json for World 143 (Velnar Second-Round Original Historical Deduction & Urban Plan).
All coordinates are in 3073x3073 grid pixel coordinates (16 m/px, origin at (1536, 1536)).
"""

import json
from pathlib import Path

OUT_PATH = Path(__file__).resolve().parent / "plan.json"


def build_plan():
    meta = {
        "world_name": "Velnar（韦尔纳地域 · 世界143二轮规划）",
        "pixel_size_m": 16,
        "map_size_px": 3073,
        "local_bbox": [1465, 1190, 1875, 1600],
        "climate": "高纬亚寒带海陆过渡气候，低雪线（约1000米），冬长雪厚，夏昼极长；西接辽阔大陆，无西海",
        "energy_path": "从未开发石油；薪柴/泥炭 → 煤炭/高山水电 → 合成丙烷（极寒主力移动燃料） → 核能热电联产 + 夏季光伏制合成甲烷储能 + 高寒固态电池 + 甲烷极轨航天",
        "airport_rule": "第01–13期使用 base 底图（内海中央仅-24米水下暗滩，无机场岛）；仅第14期（10年前–现在）使用 modern 底图（填海建成艾诺瓦机场岛）",
    }

    # Verified dry-land settlement & hub coordinates on world143/base
    places = {
        "Kovik":   {"x": 1688, "y": 1380, "name": "Kovik 科维克"},
        "Oktok":   {"x": 1540, "y": 1426, "name": "Oktok 奥克托克屿"},
        "Keln":    {"x": 1310, "y": 434,  "name": "Keln 凯尔恩"},
        "Naren":   {"x": 1976, "y": 465,  "name": "Naren 纳伦港"},
        "Torsik":  {"x": 2518, "y": 558,  "name": "Torsik 托尔西克"},
        "Sovik":   {"x": 2657, "y": 1023, "name": "Sovik 索维克"},
        "Tavo":    {"x": 2208, "y": 1037, "name": "Tavo 塔沃站"},
        "Serik":   {"x": 2222, "y": 1461, "name": "Serik 塞里克"},
        "Lomik":   {"x": 2666, "y": 1646, "name": "Lomik 洛米克"},
        "Morik":   {"x": 2110, "y": 2223, "name": "Morik 莫里克"},
        "Dornak":  {"x": 2798, "y": 2327, "name": "Dornak 多尔纳克"},
        "Brava":   {"x": 1817, "y": 2657, "name": "Brava 布拉瓦"},
        "Menta":   {"x": 1634, "y": 2249, "name": "Menta 门塔关"},
        "Rovik":   {"x": 1145, "y": 2672, "name": "Rovik 罗维克"},
        "Miren":   {"x": 518,  "y": 2420, "name": "Miren 米伦湖镇"},
        "Luma":    {"x": 373,  "y": 1997, "name": "Luma 卢马双湖"},
        "Vira":    {"x": 528,  "y": 1544, "name": "Vira 维拉谷"},
        "Norik":   {"x": 455,  "y": 538,  "name": "Norik 诺里克"},
        "Kastok":  {"x": 874,  "y": 292,  "name": "Kastok 卡斯托克"},
        "Skala":   {"x": 1028, "y": 1719, "name": "Skala 斯卡拉"},
        "Velor":   {"x": 1346, "y": 2031, "name": "Velor 韦洛尔"},
        "Aernova": {"x": 1599, "y": 1923, "name": "Aernova 艾诺瓦机场岛"},
        "WestN":   {"x": 35,   "y": 620,  "name": "← 西大陆北线"},
        "WestS":   {"x": 35,   "y": 2250, "name": "← 西大陆南线"},
    }

    # Macro geographic labels (placed collision-free by renderer)
    geo_labels = [
        {"text": "Velnar 韦尔纳内海",      "x": 1510, "y": 1680, "kind": "water",    "size": 32},
        {"text": "Nordna 诺德纳北湾",      "x": 1640, "y": 550,  "kind": "water",    "size": 30},
        {"text": "Nordna 北洋",            "x": 1150, "y": 135,  "kind": "ocean",    "size": 30},
        {"text": "Estna 东海",             "x": 2935, "y": 1420, "kind": "ocean",    "size": 30},
        {"text": "Sorna 索尔纳南海",       "x": 1460, "y": 2965, "kind": "ocean",    "size": 30},
        {"text": "Kalrun 卡尔伦雪脉",      "x": 1060, "y": 1220, "kind": "mountain", "size": 32},
        {"text": "Morun 莫伦雪山",         "x": 2430, "y": 2360, "kind": "mountain", "size": 30},
        {"text": "Taro 塔罗雪峰",          "x": 1975, "y": 1175, "kind": "mountain", "size": 22},
        {"text": "Kala 卡拉山脊",          "x": 1965, "y": 1675, "kind": "mountain", "size": 24},
        {"text": "Bram 布拉姆寒山",        "x": 1335, "y": 2385, "kind": "mountain", "size": 24},
        {"text": "Tavo 塔沃冰湖",          "x": 2115, "y": 1085, "kind": "water",    "size": 22},
        {"text": "Skalen 斯卡伦湖",        "x": 1115, "y": 1815, "kind": "water",    "size": 22},
        {"text": "Vira 维拉细河",          "x": 475,  "y": 1080, "kind": "river",    "size": 21},
        {"text": "Skala 斯卡拉峡河",       "x": 965,  "y": 1965, "kind": "river",    "size": 20},
        {"text": "Sova 索瓦河",            "x": 2445, "y": 1005, "kind": "river",    "size": 21},
        {"text": "Luma 卢马双湖",          "x": 310,  "y": 2040, "kind": "water",    "size": 22},
        {"text": "Mire 米尔千湖湿地",      "x": 545,  "y": 2450, "kind": "water",    "size": 22},
        {"text": "西接无尽大陆（无西海）", "x": 205,  "y": 1120, "kind": "plain",    "size": 25},
        {"text": "Torsik 托尔西克原",      "x": 2455, "y": 415,  "kind": "plain",    "size": 24},
        {"text": "Norik 诺里克林原",       "x": 565,  "y": 405,  "kind": "plain",    "size": 24},
    ]

    # Smooth organic hydrology for Studio.json R13, R14, R15, R16 (drawn directly onto regional relief)
    studio_hydro = {
        "r13_lake": [
            [504, 1566], [520, 1538], [548, 1524], [576, 1536], [592, 1568],
            [596, 1612], [588, 1656], [572, 1692], [546, 1712], [518, 1704],
            [498, 1672], [490, 1624], [494, 1588]
        ],
        "r13_river": [
            [522, 1536], [516, 1482], [502, 1425], [495, 1365], [508, 1300],
            [502, 1230], [488, 1160], [496, 1085], [486, 1010], [472, 930],
            [464, 855], [446, 780], [435, 705], [414, 635], [402, 565],
            [386, 495], [374, 425], [354, 368], [342, 336]
        ],
        "r14_river": [
            [975, 1758], [945, 1742], [912, 1754], [890, 1790], [886, 1838],
            [904, 1888], [935, 1932], [982, 1966], [1038, 1988], [1102, 1998],
            [1168, 2004], [1232, 2012], [1295, 2022], [1352, 2028], [1396, 2032]
        ],
        "r16_lakes": [
            [
                [264, 1792], [295, 1774], [332, 1778], [362, 1806], [374, 1848],
                [364, 1894], [340, 1934], [308, 1954], [274, 1944], [248, 1912],
                [238, 1868], [244, 1824]
            ],
            [
                [312, 2076], [348, 2064], [392, 2074], [424, 2106], [436, 2152],
                [424, 2202], [394, 2244], [352, 2262], [312, 2252], [284, 2218],
                [276, 2170], [286, 2116]
            ],
        ],
        "r15_kettle_bounds": [365, 2225, 695, 2555],
    }

    # Reusable local road geometry (Kovik estuary 410x410 px window: [1465,1190,1875,1600])
    # Century-old roads fixed in Period 08 (150-100年前):
    #   RETAINED (沿用):
    #     1) Central Tram Spine (中轴电车大道): north terrace -> Old Stone Bridge -> Sora -> Vesta Port
    #     2) North Ring Arterial (北环干道): wrapping north terrace around R08
    #     3) East Gorge Rail & Slope Ave (东峡铁路与东坡干道): east gorge -> south rail station -> Vesta Port
    #   DEMOLISHED in Period 13 (20-10年前 拆除):
    #     4) Central Park Cross-Street (中央公园穿心横街): cut E-W straight through R08 (removed to dig Central Lake!)
    #     5) Mouth Dam Causeway Road (R07 河口水坝车行堤道): heavy freight road atop R07 dam (demolished & replaced by Mouth Bridge!)
    #     6) South Quay Freight Viaduct (南岸高架货运快道): elevated truck viaduct built in P09 along Sora riverfront (torn down to restore historic waterfront!)

    RD_CENTRAL_SPINE = [[1688, 1218], [1688, 1292], [1688, 1368], [1686, 1396], [1680, 1455], [1645, 1528]]
    RD_CENTRAL_SPINE_LAKE = [
        # Retained century-old Central Tram Spine, gently curving around the eastern rim of the new Central Lake (R08)
        [1688, 1218], [1688, 1288], [1728, 1312], [1732, 1356], [1706, 1374], [1706, 1394], [1686, 1396], [1680, 1455], [1645, 1528]
    ]
    RD_NORTH_RING = [[1626, 1368], [1618, 1312], [1642, 1248], [1692, 1228], [1740, 1255], [1752, 1318], [1748, 1365]]
    RD_EAST_RAIL = [[1855, 1392], [1776, 1364], [1756, 1412], [1718, 1458], [1675, 1468], [1642, 1532]]
    RD_EAST_SLOPE_OLD = [[1748, 1365], [1762, 1315], [1774, 1258], [1722, 1205]]
    RD_CROSS_R08 = [[1618, 1336], [1660, 1336], [1705, 1336], [1752, 1336]]  # DEMOLISHED in P13
    RD_DAM_CAUSEWAY = [[1620, 1350], [1612, 1377], [1606, 1408], [1565, 1415]]  # DEMOLISHED in P13 (R07)
    RD_SOUTH_VIADUCT = [[1612, 1402], [1656, 1404], [1702, 1402], [1748, 1392], [1768, 1458]]  # DEMOLISHED in P13
    RD_WEST_SHORE = [[1618, 1312], [1614, 1355], [1610, 1410], [1626, 1475], [1632, 1538]]
    RD_KORA_BRANCH = [[1680, 1455], [1712, 1490], [1732, 1528]]
    RD_HEAT_MAIN = [[1732, 1528], [1706, 1465], [1686, 1402], [1688, 1365], [1688, 1295], [1655, 1265]]
    RD_HEAT_LAKE = [[1732, 1528], [1706, 1465], [1686, 1402], [1732, 1356], [1748, 1295], [1792, 1265]]
    RD_OKTOK_RING = [
        [1564, 1418], [1554, 1412], [1542, 1406], [1526, 1404], [1512, 1416],
        [1508, 1430], [1514, 1446], [1522, 1456], [1534, 1434], [1548, 1432],
        [1560, 1430], [1564, 1418]
    ]
    RD_NEW_EAST_SLOPE = [
        [1740, 1255], [1768, 1252], [1786, 1272], [1784, 1318], [1768, 1348], [1748, 1365]
    ]
    RD_MOUTH_BRIDGE_APPROACH = [
        [1618, 1312], [1612, 1352], [1612, 1378], [1608, 1406], [1624, 1472], [1636, 1532]
    ]
    RD_OKTOK_INTERCHANGE_RAMP = [
        [1608, 1406], [1586, 1408], [1564, 1418]
    ]
    RD_OKTOK_LOOP_RAMP = [
        [1594, 1406], [1590, 1422], [1576, 1424], [1564, 1418]
    ]

    # Exact R08 Central Lake basin (inside Studio.json R08: x=[1626,1744], y=[1293,1386])
    # Leaves a dry lakeside land peninsula on the south-west rim (x~1645..1675, y~1352..1372) for the Ferris Wheel!
    CENTRAL_LAKE_POLY = [
        [1642, 1326], [1652, 1304], [1663, 1306], [1674, 1316], [1688, 1319], [1701, 1309], [1714, 1307], [1728, 1325],
        [1726, 1348], [1708, 1362], [1682, 1360], [1668, 1356], [1656, 1359], [1648, 1354]
    ]
    CENTRAL_LAKE_CHANNEL = [[1697, 1358], [1697, 1388]]

    periods = [
        # =====================================================================
        # 01: 1500–1200年前
        # =====================================================================
        {
            "id": "01",
            "years": "1500 — 1200年前",
            "title": "科瓦双岸初火与内海冬渔",
            "regional_plate": "01",
            "local_plate": "02",
            "use_modern": False,
            "tech_phase": "起步 · 渔猎泥炭",
            "regional_summary": [
                "最早定居点落在城中河科瓦河（Kova）S弯两岸：北岸诺拉、南岸索拉冬住半地穴草皮木屋，靠泥炭与枯木过冬。",
                "西接无尽针叶林大陆（无西海），东、南、北三面环冷海；韦尔纳内海中央仅-24米水下暗滩，是夏季鳕鱼富矿，无机场岛。",
                "先民沿内海探索北湾岛群与门塔南口，并顺西麓维拉细河（R13）与米尔千湖湿地（R15）初辟季节猎路。"
            ],
            "local_summary": [
                "诺拉氏族占科瓦河弯北侧平缓内滩，挖泥炭窖并试垦大麦芜菁；索拉氏族占南岸深水弯搭熏鱼架与独木舟滩。",
                "约1320年前，严冬冰封渡口促成两族在河弯中段合架首座原木叠梁桥（老木桥），合并称科维克（Kovik）。",
                "河口外奥克托克屿（R12）用作春冬猎海豹与晒干鱼营地；此时河口全为自然滩涂，无水坝、无中央湖。"
            ],
            "regional": {
                "settlements": [
                    {"id": "Kovik",  "name": "Kovik 科维克", "tier": "town"},
                    {"id": "Oktok",  "name": "Oktok 渔营",   "tier": "village"},
                    {"id": "Naren",  "name": "Naren 北东营", "tier": "village"},
                    {"id": "Keln",   "name": "Keln 北西营",  "tier": "village"},
                    {"id": "Velor",  "name": "Velor 韦洛尔", "tier": "village"},
                    {"id": "Menta",  "name": "Menta 门塔营", "tier": "village"},
                    {"id": "Miren",  "name": "Miren 湖猎营", "tier": "village"},
                ],
                "urban_zones": [],
                "land_zones": [
                    {"kind": "farm", "centers": [[1690, 1320, 68, 56], [1685, 1418, 58, 46]], "max_elev": 65, "max_slope": 9},
                ],
                "land_routes": [
                    {"from": "Kovik", "to": "Serik", "type": "sled"},
                    {"from": "Menta", "to": "Brava", "type": "sled"},
                    {"from": "Velor", "to": "Miren", "type": "sled"},
                ],
                "water_routes": [
                    {"from": "Kovik", "to": "Oktok", "type": "inland"},
                    {"from": "Oktok", "to": "Naren", "type": "inland", "waypoints": [[1580, 1080], [1760, 650]]},
                    {"from": "Oktok", "to": "Keln",  "type": "inland", "waypoints": [[1530, 1040], [1460, 620]]},
                    {"from": "Oktok", "to": "Velor", "type": "inland", "waypoints": [[1520, 1740]]},
                    {"from": "Oktok", "to": "Menta", "type": "inland", "waypoints": [[1585, 1890]]},
                ],
                "industries": [
                    {"x": 1599, "y": 1923, "cat": "fish",   "tag": "水下暗滩鳕鱼场"},
                    {"x": 1768, "y": 1310, "cat": "timber", "tag": "泥炭与针叶林采伐"},
                    {"x": 545,  "y": 2365, "cat": "fish",   "tag": "千湖冬捕与泥炭"},
                ],
            },
            "local": {
                "has_dam": False,
                "has_central_lake": False,
                "zones": [
                    {"kind": "clan", "poly": [[1662, 1338], [1714, 1338], [1716, 1372], [1660, 1374]], "label": "诺拉氏族冬屋"},
                    {"kind": "clan", "poly": [[1656, 1392], [1712, 1392], [1708, 1424], [1656, 1420]], "label": "索拉舟渔聚落"},
                    {"kind": "farm", "poly": [[1640, 1278], [1728, 1278], [1730, 1334], [1642, 1334]], "label": "北台大麦与芜菁田"},
                ],
                "paths": [
                    {"type": "dirt", "pts": [[1622, 1381], [1664, 1358], [1688, 1358], [1748, 1362]]},
                    {"type": "dirt", "pts": [[1688, 1358], [1686, 1404], [1678, 1445]]},
                    {"type": "dirt", "pts": [[1686, 1358], [1685, 1296]]},
                ],
                "ferries": [
                    {"pts": [[1618, 1381], [1582, 1406], [1550, 1428]]},
                    {"pts": [[1618, 1381], [1562, 1345], [1525, 1245]]},
                ],
                "bridges": [
                    {"pts": [[1688, 1376], [1688, 1392]], "style": "wood", "label": "老木桥(1320年前)"},
                ],
                "markers": [
                    {"x": 1622, "y": 1381, "kind": "wharf", "label": "河口独木舟滩"},
                    {"x": 1540, "y": 1426, "kind": "camp",  "label": "奥克托克海豹岩"},
                    {"x": 1758, "y": 1364, "kind": "wood",  "label": "东峡拦木堰"},
                ],
            },
        },

        # =====================================================================
        # 02: 1200–900年前 (小冰期严寒倒退 + 石桥重建)
        # =====================================================================
        {
            "id": "02",
            "years": "1200 — 900年前",
            "title": "小冰期受挫、石桥立邑与西原绕行",
            "regional_plate": "03",
            "local_plate": "04",
            "use_modern": False,
            "tech_phase": "倒退/挫折 · 小冰期封雪",
            "regional_summary": [
                "约1050年前突遇持续数十年的小冰期寒潮，雪线压低、北湾早冻，高海拔塔沃/斯卡拉山道被迫废弃（技术与拓荒倒退）。",
                "极寒动因反倒逼出适应：商队绕开冰雪高山，借平缓的米尔千湖（R15）与卢马双湖（R16）踏出冬季雪橇道，直通西大陆腹地。",
                "南端绕过布拉姆寒山（R10）东侧垭口在布拉瓦三角洲（Brava）立外洋渔村；北湾两岸纳伦、凯尔恩建起观冰烽台。"
            ],
            "local_summary": [
                "约1040年前春汛巨型冰凌撞毁老木桥并冲垮索拉木屋，两族彻底合流，采东崖花岗岩砌高石堤并改建单孔“诺拉石拱桥”。",
                "北岸围起防风木栅形成老集市，东峡口增设防冰石堰；南岸改建避风木船坞与咸鱼盐仓。",
                "奥克托克屿（R12）竖起烧鲸油与泥炭的石砌篝火灯塔，引航内海帆船避开河口暗礁。"
            ],
            "regional": {
                "settlements": [
                    {"id": "Kovik",  "name": "Kovik 科维克", "tier": "town"},
                    {"id": "Oktok",  "name": "Oktok 灯塔屿", "tier": "village"},
                    {"id": "Naren",  "name": "Naren 纳伦港", "tier": "town"},
                    {"id": "Keln",   "name": "Keln 烽台",    "tier": "village"},
                    {"id": "Sovik",  "name": "Sovik 索维克", "tier": "village"},
                    {"id": "Serik",  "name": "Serik 塞里克", "tier": "village"},
                    {"id": "Brava",  "name": "Brava 布拉瓦", "tier": "village"},
                    {"id": "Menta",  "name": "Menta 门塔关", "tier": "village"},
                    {"id": "Rovik",  "name": "Rovik 罗维克", "tier": "village"},
                    {"id": "Miren",  "name": "Miren 米伦",   "tier": "village"},
                    {"id": "Luma",   "name": "Luma 卢马",    "tier": "village"},
                    {"id": "Norik",  "name": "Norik 诺里克", "tier": "village"},
                    {"id": "Velor",  "name": "Velor 韦洛尔", "tier": "village"},
                ],
                "urban_zones": [],
                "land_zones": [
                    {"kind": "farm", "centers": [[1690, 1315, 76, 65], [1820, 2640, 88, 66], [420, 2120, 95, 75]], "max_elev": 190, "max_slope": 9},
                ],
                "land_routes": [
                    {"from": "Kovik", "to": "Serik", "type": "sled"},
                    {"from": "Serik", "to": "Sovik", "type": "sled"},
                    {"from": "Menta", "to": "Brava", "type": "sled"},
                    {"from": "Brava", "to": "Rovik", "type": "sled"},
                    {"from": "Rovik", "to": "Miren", "type": "sled"},
                    {"from": "Miren", "to": "Luma",  "type": "sled"},
                    {"from": "Luma",  "to": "WestS", "type": "sled"},
                    {"from": "Norik", "to": "WestN", "type": "sled"},
                ],
                "water_routes": [
                    {"from": "Kovik", "to": "Oktok", "type": "inland"},
                    {"from": "Oktok", "to": "Naren", "type": "inland", "waypoints": [[1585, 1080], [1760, 640]]},
                    {"from": "Oktok", "to": "Keln",  "type": "inland", "waypoints": [[1525, 1040], [1440, 610]]},
                    {"from": "Oktok", "to": "Menta", "type": "inland", "waypoints": [[1580, 1890]]},
                    {"from": "Oktok", "to": "Velor", "type": "inland", "waypoints": [[1510, 1750]]},
                    {"from": "Naren", "to": "Sovik", "type": "ocean",  "waypoints": [[2350, 210], [2860, 560]]},
                ],
                "industries": [
                    {"x": 1599, "y": 1923, "cat": "fish",   "tag": "暗滩冬渔场(水下)"},
                    {"x": 1976, "y": 465,  "cat": "fish",   "tag": "北湾捕鲸与干鳕"},
                    {"x": 455,  "y": 538,  "cat": "timber", "tag": "西陆毛皮雪橇驿"},
                    {"x": 2222, "y": 1461, "cat": "timber", "tag": "塞里克炭窑"},
                ],
            },
            "local": {
                "has_dam": False,
                "has_central_lake": False,
                "zones": [
                    {"kind": "oldtown", "poly": [[1654, 1334], [1720, 1334], [1722, 1372], [1654, 1374]], "label": "诺拉木栅老集"},
                    {"kind": "yard",    "poly": [[1654, 1392], [1720, 1392], [1716, 1430], [1652, 1428]], "label": "索拉石堤船坞"},
                    {"kind": "farm",    "poly": [[1628, 1254], [1736, 1254], [1738, 1330], [1630, 1330]], "label": "北台耐寒麦牧田"},
                ],
                "paths": [
                    {"type": "stone", "pts": [[1624, 1380], [1660, 1358], [1688, 1358], [1752, 1364]]},
                    {"type": "stone", "pts": [[1688, 1358], [1686, 1404], [1680, 1448]]},
                    {"type": "dirt",  "pts": [[1688, 1358], [1688, 1265]]},
                    {"type": "dirt",  "pts": [[1752, 1364], [1815, 1382]]},
                ],
                "ferries": [
                    {"pts": [[1618, 1380], [1580, 1405], [1548, 1428]]},
                    {"pts": [[1618, 1380], [1560, 1330], [1525, 1230]]},
                    {"pts": [[1618, 1380], [1565, 1485], [1535, 1585]]},
                ],
                "bridges": [
                    {"pts": [[1688, 1375], [1688, 1392]], "style": "stone", "label": "诺拉石拱桥(1040年前)"},
                ],
                "markers": [
                    {"x": 1624, "y": 1380, "kind": "wharf",  "label": "河口石码"},
                    {"x": 1540, "y": 1426, "kind": "beacon", "label": "奥克托克篝火灯塔"},
                    {"x": 1762, "y": 1364, "kind": "mill",   "label": "东峡防冰水磨堰"},
                    {"x": 1688, "y": 1354, "kind": "civic",  "label": "两族合议木厅"},
                ],
            },
        },

        # =====================================================================
        # 03: 900–600年前 (水力磨坊跃升与西陆通商)
        # =====================================================================
        {
            "id": "03",
            "years": "900 — 600年前",
            "title": "西陆通商、河谷水力与城坊初成",
            "regional_plate": "05",
            "local_plate": "06",
            "use_modern": False,
            "tech_phase": "跃升 · 水力与帆贸",
            "regional_summary": [
                "气候回暖触发第一次技术跃升：水力锯木、水碓冶铁与深腹风帆商船普及，西麓维拉细河（R13）与斯卡拉峡河（R14）通木排。",
                "西侧无海、陆路无垠，诺里克、维拉、卢马、米伦形成南北贯通的西陆大商道，直出图外大陆换回燕麦、铁器与毛皮。",
                "科维克升为区域都城；东侧托尔西克、洛米克与南端布拉瓦三角洲连成环海帆运网，斯卡伦湖畔初现露天铜矿营。"
            ],
            "local_summary": [
                "北岸沿西滨筑起防风石墙，老集市扩为石砌议事广场；约740年前在上游峡口建成第二座跨河石桥（峡门水闸桥）。",
                "南岸出现长途雪橇换乘驿坪；呛烟的石灰窑迁往东南远角科拉岬，城内首次实行功能分区。",
                "河口湾首次清淤打桩，石砌北岸街与峡口路成为后续八百年的老城干道雏形。"
            ],
            "regional": {
                "settlements": [
                    {"id": "Kovik",  "name": "Kovik 科维克", "tier": "capital"},
                    {"id": "Oktok",  "name": "Oktok 港屿",   "tier": "village"},
                    {"id": "Naren",  "name": "Naren 纳伦港", "tier": "city"},
                    {"id": "Keln",   "name": "Keln 凯尔恩",  "tier": "town"},
                    {"id": "Torsik", "name": "Torsik 牧原",  "tier": "town"},
                    {"id": "Sovik",  "name": "Sovik 索维克", "tier": "town"},
                    {"id": "Serik",  "name": "Serik 塞里克", "tier": "town"},
                    {"id": "Lomik",  "name": "Lomik 盐港",   "tier": "town"},
                    {"id": "Brava",  "name": "Brava 布拉瓦", "tier": "town"},
                    {"id": "Menta",  "name": "Menta 门塔关", "tier": "town"},
                    {"id": "Rovik",  "name": "Rovik 罗维克", "tier": "town"},
                    {"id": "Miren",  "name": "Miren 米伦",   "tier": "town"},
                    {"id": "Luma",   "name": "Luma 卢马",    "tier": "town"},
                    {"id": "Vira",   "name": "Vira 维拉谷",  "tier": "town"},
                    {"id": "Norik",  "name": "Norik 诺里克", "tier": "town"},
                    {"id": "Kastok", "name": "Kastok 北岬",  "tier": "village"},
                    {"id": "Skala",  "name": "Skala 铜矿营", "tier": "village"},
                    {"id": "Velor",  "name": "Velor 韦洛尔", "tier": "town"},
                ],
                "urban_zones": [
                    {"x": 1688, "y": 1375, "rx": 65, "ry": 65},
                ],
                "land_zones": [
                    {"kind": "farm", "centers": [[1690, 1300, 82, 72], [2500, 560, 165, 130], [1820, 2630, 125, 85], [390, 2060, 155, 145], [530, 2390, 125, 110], [490, 520, 145, 120]], "max_elev": 260, "max_slope": 11},
                ],
                "land_routes": [
                    {"from": "Kovik",  "to": "Serik",  "type": "road"},
                    {"from": "Serik",  "to": "Sovik",  "type": "road"},
                    {"from": "Sovik",  "to": "Torsik", "type": "sled"},
                    {"from": "Torsik", "to": "Naren",  "type": "sled"},
                    {"from": "Serik",  "to": "Lomik",  "type": "sled"},
                    {"from": "Menta",  "to": "Brava",  "type": "road"},
                    {"from": "Brava",  "to": "Rovik",  "type": "sled"},
                    {"from": "Rovik",  "to": "Miren",  "type": "road"},
                    {"from": "Miren",  "to": "Luma",   "type": "road"},
                    {"from": "Luma",   "to": "Vira",   "type": "sled"},
                    {"from": "Vira",   "to": "Norik",  "type": "road"},
                    {"from": "Norik",  "to": "Kastok", "type": "sled"},
                    {"from": "Kastok", "to": "Keln",   "type": "sled"},
                    {"from": "Luma",   "to": "WestS",  "type": "road"},
                    {"from": "Norik",  "to": "WestN",  "type": "road"},
                    {"from": "Velor",  "to": "Skala",  "type": "sled"},
                ],
                "water_routes": [
                    {"from": "Kovik",  "to": "Oktok",  "type": "inland"},
                    {"from": "Oktok",  "to": "Naren",  "type": "inland", "waypoints": [[1585, 1080], [1760, 640]]},
                    {"from": "Oktok",  "to": "Keln",   "type": "inland", "waypoints": [[1525, 1040], [1440, 610]]},
                    {"from": "Oktok",  "to": "Menta",  "type": "inland", "waypoints": [[1585, 1890]]},
                    {"from": "Oktok",  "to": "Velor",  "type": "inland", "waypoints": [[1510, 1750]]},
                    {"from": "Naren",  "to": "Sovik",  "type": "ocean",  "waypoints": [[2350, 210], [2860, 560]]},
                    {"from": "Sovik",  "to": "Lomik",  "type": "ocean",  "waypoints": [[2875, 1340]]},
                    {"from": "Lomik",  "to": "Brava",  "type": "ocean",  "waypoints": [[2920, 2450], [2380, 2900]]},
                    {"from": "Brava",  "to": "Rovik",  "type": "ocean",  "waypoints": [[1480, 2860]]},
                    {"from": "Keln",   "to": "Kastok", "type": "ocean",  "waypoints": [[1120, 210]]},
                ],
                "industries": [
                    {"x": 1599, "y": 1923, "cat": "fish",   "tag": "内海暗滩渔场"},
                    {"x": 1028, "y": 1719, "cat": "mining", "tag": "斯卡伦露天铜矿"},
                    {"x": 528,  "y": 1544, "cat": "timber", "tag": "维拉河放排伐木"},
                    {"x": 2518, "y": 558,  "cat": "farm",   "tag": "托尔西克乳畜原"},
                    {"x": 373,  "y": 1997, "cat": "farm",   "tag": "卢马双湖粮仓"},
                ],
            },
            "local": {
                "has_dam": False,
                "has_central_lake": False,
                "zones": [
                    {"kind": "oldtown", "poly": [[1640, 1326], [1732, 1326], [1736, 1372], [1638, 1374]], "label": "诺拉石墙老城"},
                    {"kind": "yard",    "poly": [[1642, 1392], [1732, 1392], [1728, 1440], [1640, 1438]], "label": "索拉船场与雪橇驿"},
                    {"kind": "farm",    "poly": [[1620, 1236], [1744, 1236], [1744, 1322], [1622, 1322]], "label": "北台耕作与牧草带"},
                    {"kind": "yard",    "poly": [[1706, 1514], [1754, 1514], [1752, 1544], [1704, 1544]], "label": "科拉岬石灰窑"},
                ],
                "paths": [
                    {"type": "stone", "pts": [[1620, 1380], [1652, 1356], [1688, 1356], [1758, 1364]]},
                    {"type": "stone", "pts": [[1688, 1255], [1688, 1356], [1686, 1404], [1680, 1456]]},
                    {"type": "dirt",  "pts": [[1680, 1456], [1724, 1522]]},
                    {"type": "dirt",  "pts": [[1758, 1364], [1752, 1412], [1718, 1452]]},
                    {"type": "dirt",  "pts": [[1758, 1364], [1828, 1386]]},
                ],
                "ferries": [
                    {"pts": [[1618, 1380], [1580, 1405], [1548, 1428]]},
                    {"pts": [[1618, 1380], [1558, 1310], [1520, 1220]]},
                    {"pts": [[1618, 1380], [1565, 1485], [1535, 1585]]},
                ],
                "bridges": [
                    {"pts": [[1688, 1375], [1688, 1392]], "style": "stone", "label": "诺拉石拱桥"},
                    {"pts": [[1762, 1355], [1762, 1372]], "style": "stone", "label": "峡门水闸桥(740年前)"},
                ],
                "markers": [
                    {"x": 1688, "y": 1352, "kind": "civic",  "label": "科维克议事广场"},
                    {"x": 1622, "y": 1380, "kind": "wharf",  "label": "河口疏浚商港"},
                    {"x": 1540, "y": 1426, "kind": "beacon", "label": "奥克托克检疫灯塔"},
                    {"x": 1730, "y": 1528, "kind": "ind",    "label": "科拉石灰窑"},
                ],
            },
        },

        # =====================================================================
        # 04: 600–300年前 (林木枯竭停滞 → 煤焦突围与深水港南迁)
        # =====================================================================
        {
            "id": "04",
            "years": "600 — 300年前",
            "title": "薪炭枯竭停滞、无油确认与煤焦突围",
            "regional_plate": "07",
            "local_plate": "08",
            "use_modern": False,
            "tech_phase": "停滞 → 煤焦突围",
            "regional_summary": [
                "500–400年前遭遇首次生态停滞：近城针叶林与表层泥炭采竭，严冬断柴频发，人口与造船停滞百年。",
                "能源绝境迫使探矿队深入莫伦雪山（Morik）与塞里克（Serik）掘出厚层烟煤与铁矿；多次深钻证实本地古老地层毫无石油。",
                "380年前燃煤明轮蒸汽船问世，索维克、布拉瓦、多尔纳克兴起煤铁港口，但黑烟与运煤运力瓶颈制约进一步跃升。"
            ],
            "local_summary": [
                "吃水更深的蒸汽运煤船无法进入浅窄老河口湾，科维克在西南平岬开辟韦斯塔深水煤港（Vesta），奥克托克屿改建外港储煤栈。",
                "索拉旧船坞改建成科瓦煤气焦炭坊，用粗煤气点灯与供暖；但冬季低空逆温把浓烟压在河谷，黑雪与肺病肆虐。",
                "北台农田开始让位给石砌窄巷，但尚未大规模铺开全城格网，仍处于合理渐进演化期。"
            ],
            "regional": {
                "settlements": [
                    {"id": "Kovik",  "name": "Kovik 科维克", "tier": "capital"},
                    {"id": "Oktok",  "name": "Oktok 储煤屿", "tier": "village"},
                    {"id": "Naren",  "name": "Naren 纳伦港", "tier": "city"},
                    {"id": "Keln",   "name": "Keln 凯尔恩",  "tier": "town"},
                    {"id": "Torsik", "name": "Torsik 托尔西克", "tier": "town"},
                    {"id": "Sovik",  "name": "Sovik 索维克", "tier": "city"},
                    {"id": "Serik",  "name": "Serik 煤谷镇", "tier": "town"},
                    {"id": "Lomik",  "name": "Lomik 洛米克", "tier": "town"},
                    {"id": "Morik",  "name": "Morik 煤铁矿", "tier": "town"},
                    {"id": "Dornak", "name": "Dornak 矿港",  "tier": "town"},
                    {"id": "Brava",  "name": "Brava 布拉瓦", "tier": "city"},
                    {"id": "Menta",  "name": "Menta 门塔关", "tier": "town"},
                    {"id": "Rovik",  "name": "Rovik 罗维克", "tier": "town"},
                    {"id": "Miren",  "name": "Miren 米伦",   "tier": "town"},
                    {"id": "Luma",   "name": "Luma 卢马",    "tier": "town"},
                    {"id": "Vira",   "name": "Vira 维拉谷",  "tier": "town"},
                    {"id": "Norik",  "name": "Norik 诺里克", "tier": "town"},
                    {"id": "Kastok", "name": "Kastok 卡斯托克", "tier": "village"},
                    {"id": "Skala",  "name": "Skala 铜矿",   "tier": "town"},
                    {"id": "Velor",  "name": "Velor 韦洛尔", "tier": "town"},
                ],
                "urban_zones": [
                    {"x": 1688, "y": 1385, "rx": 82, "ry": 82},
                    {"x": 2657, "y": 1023, "rx": 62, "ry": 52},
                    {"x": 1817, "y": 2657, "rx": 65, "ry": 52},
                ],
                "land_zones": [
                    {"kind": "farm", "centers": [[2500, 560, 175, 135], [1820, 2630, 130, 90], [390, 2060, 165, 150], [530, 2390, 130, 115], [490, 520, 155, 125]], "max_elev": 265, "max_slope": 11},
                ],
                "land_routes": [
                    {"from": "Kovik",  "to": "Serik",  "type": "road"},
                    {"from": "Serik",  "to": "Sovik",  "type": "road"},
                    {"from": "Sovik",  "to": "Torsik", "type": "road"},
                    {"from": "Torsik", "to": "Naren",  "type": "road"},
                    {"from": "Serik",  "to": "Morik",  "type": "road"},
                    {"from": "Morik",  "to": "Dornak", "type": "road"},
                    {"from": "Serik",  "to": "Lomik",  "type": "road"},
                    {"from": "Menta",  "to": "Brava",  "type": "road"},
                    {"from": "Brava",  "to": "Rovik",  "type": "road"},
                    {"from": "Rovik",  "to": "Miren",  "type": "road"},
                    {"from": "Miren",  "to": "Luma",   "type": "road"},
                    {"from": "Luma",   "to": "Vira",   "type": "road"},
                    {"from": "Vira",   "to": "Norik",  "type": "road"},
                    {"from": "Norik",  "to": "Kastok", "type": "sled"},
                    {"from": "Kastok", "to": "Keln",   "type": "sled"},
                    {"from": "Luma",   "to": "WestS",  "type": "road"},
                    {"from": "Norik",  "to": "WestN",  "type": "road"},
                    {"from": "Velor",  "to": "Skala",  "type": "road"},
                ],
                "water_routes": [
                    {"from": "Kovik",  "to": "Oktok",  "type": "inland"},
                    {"from": "Oktok",  "to": "Naren",  "type": "inland", "waypoints": [[1585, 1080], [1760, 640]]},
                    {"from": "Oktok",  "to": "Keln",   "type": "inland", "waypoints": [[1525, 1040], [1440, 610]]},
                    {"from": "Oktok",  "to": "Menta",  "type": "inland", "waypoints": [[1585, 1890]]},
                    {"from": "Oktok",  "to": "Velor",  "type": "inland", "waypoints": [[1510, 1750]]},
                    {"from": "Naren",  "to": "Sovik",  "type": "ocean",  "waypoints": [[2350, 210], [2860, 560]]},
                    {"from": "Sovik",  "to": "Lomik",  "type": "ocean",  "waypoints": [[2875, 1340]]},
                    {"from": "Lomik",  "to": "Dornak", "type": "ocean",  "waypoints": [[2925, 1980]]},
                    {"from": "Dornak", "to": "Brava",  "type": "ocean",  "waypoints": [[2450, 2890]]},
                    {"from": "Brava",  "to": "Rovik",  "type": "ocean",  "waypoints": [[1480, 2860]]},
                    {"from": "Keln",   "to": "Kastok", "type": "ocean",  "waypoints": [[1120, 210]]},
                ],
                "industries": [
                    {"x": 2110, "y": 2223, "cat": "mining", "tag": "莫里克烟煤铁矿"},
                    {"x": 2222, "y": 1461, "cat": "mining", "tag": "塞里克煤矿(无油)"},
                    {"x": 1028, "y": 1719, "cat": "mining", "tag": "斯卡伦铜矿"},
                    {"x": 2657, "y": 1023, "cat": "energy", "tag": "索维克炼焦蒸汽港"},
                    {"x": 373,  "y": 1997, "cat": "farm",   "tag": "西原粮仓补给"},
                ],
            },
            "local": {
                "has_dam": False,
                "has_central_lake": False,
                "zones": [
                    {"kind": "oldtown", "poly": [[1630, 1312], [1740, 1312], [1742, 1372], [1630, 1374]], "label": "诺拉老城扩街"},
                    {"kind": "ind",     "poly": [[1638, 1392], [1736, 1392], [1732, 1446], [1636, 1444]], "label": "索拉煤气焦炭坊"},
                    {"kind": "port",    "poly": [[1606, 1502], [1668, 1502], [1666, 1554], [1606, 1554]], "label": "韦斯塔深水煤港"},
                    {"kind": "farm",    "poly": [[1620, 1226], [1744, 1226], [1746, 1308], [1622, 1308]], "label": "北台缩减农田"},
                    {"kind": "yard",    "poly": [[1512, 1404], [1564, 1404], [1564, 1456], [1512, 1456]], "label": "奥克托克储煤栈"},
                ],
                "paths": [
                    {"type": "stone", "pts": [[1620, 1380], [1652, 1356], [1688, 1356], [1758, 1364]]},
                    {"type": "road",  "pts": [[1688, 1235], [1688, 1356], [1686, 1404], [1680, 1456], [1645, 1528]]},
                    {"type": "road",  "pts": [[1680, 1456], [1728, 1528]]},
                    {"type": "road",  "pts": [[1758, 1364], [1845, 1390]]},
                ],
                "ferries": [
                    {"pts": [[1618, 1380], [1580, 1405], [1548, 1428]]},
                    {"pts": [[1635, 1545], [1575, 1545], [1535, 1590]]},
                    {"pts": [[1618, 1380], [1558, 1310], [1520, 1220]]},
                ],
                "bridges": [
                    {"pts": [[1688, 1375], [1688, 1392]], "style": "stone", "label": "诺拉石拱桥"},
                    {"pts": [[1762, 1355], [1762, 1372]], "style": "stone", "label": "峡门水闸桥"},
                ],
                "markers": [
                    {"x": 1688, "y": 1352, "kind": "civic", "label": "老城市政广场"},
                    {"x": 1636, "y": 1532, "kind": "port",  "label": "韦斯塔蒸汽煤港"},
                    {"x": 1672, "y": 1418, "kind": "ind",   "label": "科瓦煤气厂"},
                    {"x": 1540, "y": 1426, "kind": "ind",   "label": "奥克托克储煤栈"},
                ],
            },
        },

        # =====================================================================
        # 05: 300–250年前 (高山水电跃升 + 300-50年前大扩张启幕 + 建R07河口水坝)
        # =====================================================================
        {
            "id": "05",
            "years": "300 — 250年前",
            "title": "高山水电跃升、大扩张启幕与河口筑坝",
            "regional_plate": "09",
            "local_plate": "10",
            "use_modern": False,
            "tech_phase": "跃升 · 高山水电",
            "regional_summary": [
                "严冬煤烟窒息倒逼能源跃升：工程师利用1264米塔沃冰湖与斯卡拉峡河（R14）巨大落差建成首批高山水电站，高压电翻山入城。",
                "300–50年前“全力扩张期”拉开帷幕：东西硬化公路网打通塞里克、索维克与纳伦；西麓维拉细河（R13）也建起小型水力锯木厂。",
                "南端门塔关沿布拉姆寒山（R10）东侧修筑宽石砌马车大道通往布拉瓦，内海与东海蒸汽货轮航次翻倍。"
            ],
            "local_summary": [
                "科维克启动300年大扩张：征用北台大半农田开辟规整北城街区，并铺设第一条沿南北中轴运行的有轨电车。",
                "为阻挡春季海冰倒灌河口并方便煤车直通奥克托克储煤岛，在河口咽喉（区域7）建起混凝土“科瓦河口水坝”兼车行堤道！",
                "南岸沿东峡口与韦斯塔港之间迅速建起大片工人街坊与机械厂，城市建成面积五十年翻倍。"
            ],
            "regional": {
                "settlements": [
                    {"id": "Kovik",  "name": "Kovik 科维克", "tier": "capital"},
                    {"id": "Oktok",  "name": "Oktok 煤栈屿", "tier": "town"},
                    {"id": "Naren",  "name": "Naren 纳伦港", "tier": "city"},
                    {"id": "Keln",   "name": "Keln 凯尔恩",  "tier": "town"},
                    {"id": "Torsik", "name": "Torsik 托尔西克", "tier": "town"},
                    {"id": "Sovik",  "name": "Sovik 索维克", "tier": "city"},
                    {"id": "Tavo",   "name": "Tavo 水电坝",  "tier": "town"},
                    {"id": "Serik",  "name": "Serik 塞里克", "tier": "town"},
                    {"id": "Lomik",  "name": "Lomik 洛米克", "tier": "town"},
                    {"id": "Morik",  "name": "Morik 莫里克", "tier": "town"},
                    {"id": "Dornak", "name": "Dornak 多尔纳克", "tier": "town"},
                    {"id": "Brava",  "name": "Brava 布拉瓦", "tier": "city"},
                    {"id": "Menta",  "name": "Menta 门塔关", "tier": "town"},
                    {"id": "Rovik",  "name": "Rovik 罗维克", "tier": "town"},
                    {"id": "Miren",  "name": "Miren 米伦",   "tier": "town"},
                    {"id": "Luma",   "name": "Luma 卢马",    "tier": "town"},
                    {"id": "Vira",   "name": "Vira 维拉谷",  "tier": "town"},
                    {"id": "Norik",  "name": "Norik 诺里克", "tier": "town"},
                    {"id": "Kastok", "name": "Kastok 卡斯托克", "tier": "village"},
                    {"id": "Skala",  "name": "Skala 峡水电", "tier": "town"},
                    {"id": "Velor",  "name": "Velor 韦洛尔", "tier": "town"},
                ],
                "urban_zones": [
                    {"x": 1688, "y": 1385, "rx": 105, "ry": 120},
                    {"x": 2657, "y": 1023, "rx": 78, "ry": 64},
                    {"x": 1817, "y": 2657, "rx": 82, "ry": 65},
                ],
                "land_zones": [
                    {"kind": "farm", "centers": [[2500, 560, 185, 140], [1820, 2630, 140, 95], [390, 2060, 175, 160], [530, 2390, 140, 120], [490, 520, 165, 130]], "max_elev": 270, "max_slope": 12},
                ],
                "land_routes": [
                    {"from": "Kovik",  "to": "Tavo",   "type": "road"},
                    {"from": "Tavo",   "to": "Sovik",  "type": "road"},
                    {"from": "Kovik",  "to": "Serik",  "type": "road"},
                    {"from": "Serik",  "to": "Sovik",  "type": "road"},
                    {"from": "Sovik",  "to": "Torsik", "type": "road"},
                    {"from": "Torsik", "to": "Naren",  "type": "road"},
                    {"from": "Serik",  "to": "Morik",  "type": "road"},
                    {"from": "Morik",  "to": "Dornak", "type": "road"},
                    {"from": "Serik",  "to": "Lomik",  "type": "road"},
                    {"from": "Menta",  "to": "Brava",  "type": "road"},
                    {"from": "Brava",  "to": "Rovik",  "type": "road"},
                    {"from": "Rovik",  "to": "Miren",  "type": "road"},
                    {"from": "Miren",  "to": "Luma",   "type": "road"},
                    {"from": "Luma",   "to": "Vira",   "type": "road"},
                    {"from": "Vira",   "to": "Norik",  "type": "road"},
                    {"from": "Norik",  "to": "Kastok", "type": "road"},
                    {"from": "Kastok", "to": "Keln",   "type": "road"},
                    {"from": "Luma",   "to": "WestS",  "type": "road"},
                    {"from": "Norik",  "to": "WestN",  "type": "road"},
                    {"from": "Velor",  "to": "Skala",  "type": "road"},
                    {"from": "Skala",  "to": "Vira",   "type": "sled"},
                ],
                "water_routes": [
                    {"from": "Kovik",  "to": "Oktok",  "type": "inland"},
                    {"from": "Oktok",  "to": "Naren",  "type": "inland", "waypoints": [[1585, 1080], [1760, 640]]},
                    {"from": "Oktok",  "to": "Keln",   "type": "inland", "waypoints": [[1525, 1040], [1440, 610]]},
                    {"from": "Oktok",  "to": "Menta",  "type": "inland", "waypoints": [[1585, 1890]]},
                    {"from": "Oktok",  "to": "Velor",  "type": "inland", "waypoints": [[1510, 1750]]},
                    {"from": "Naren",  "to": "Sovik",  "type": "ocean",  "waypoints": [[2350, 210], [2860, 560]]},
                    {"from": "Sovik",  "to": "Lomik",  "type": "ocean",  "waypoints": [[2875, 1340]]},
                    {"from": "Lomik",  "to": "Dornak", "type": "ocean",  "waypoints": [[2925, 1980]]},
                    {"from": "Dornak", "to": "Brava",  "type": "ocean",  "waypoints": [[2450, 2890]]},
                    {"from": "Brava",  "to": "Rovik",  "type": "ocean",  "waypoints": [[1480, 2860]]},
                    {"from": "Keln",   "to": "Kastok", "type": "ocean",  "waypoints": [[1120, 210]]},
                ],
                "industries": [
                    {"x": 2208, "y": 1037, "cat": "hydro",  "tag": "塔沃高山水电站"},
                    {"x": 1028, "y": 1719, "cat": "hydro",  "tag": "斯卡拉峡水电"},
                    {"x": 528,  "y": 1544, "cat": "hydro",  "tag": "维拉河水力锯木"},
                    {"x": 2110, "y": 2223, "cat": "mining", "tag": "莫里克煤铁矿"},
                    {"x": 2657, "y": 1023, "cat": "energy", "tag": "索维克煤化工试制"},
                ],
            },
            "local": {
                "has_dam": True,
                "has_central_lake": False,
                "zones": [
                    {"kind": "oldtown", "poly": [[1628, 1312], [1744, 1312], [1746, 1372], [1626, 1374]], "label": "诺拉中心老城"},
                    {"kind": "grid",    "poly": [[1624, 1228], [1746, 1228], [1746, 1310], [1624, 1310]], "label": "北城扩张格网"},
                    {"kind": "ind",     "poly": [[1630, 1392], [1744, 1392], [1738, 1468], [1628, 1466]], "label": "索拉机械与煤气厂"},
                    {"kind": "port",    "poly": [[1604, 1498], [1670, 1498], [1668, 1556], [1604, 1556]], "label": "韦斯塔深水港"},
                    {"kind": "yard",    "poly": [[1702, 1512], [1758, 1512], [1756, 1546], [1702, 1546]], "label": "科拉造船厂"},
                    {"kind": "yard",    "poly": [[1508, 1400], [1566, 1400], [1566, 1458], [1508, 1458]], "label": "奥克托克储煤岛"},
                ],
                "paths": [
                    {"type": "tram", "pts": RD_CENTRAL_SPINE},
                    {"type": "road", "pts": RD_WEST_SHORE},
                    {"type": "road", "pts": RD_DAM_CAUSEWAY},
                    {"type": "road", "pts": [[1622, 1356], [1756, 1364], [1845, 1390]]},
                    {"type": "road", "pts": RD_KORA_BRANCH},
                ],
                "ferries": [
                    {"pts": [[1635, 1545], [1575, 1545], [1535, 1590]]},
                    {"pts": [[1614, 1350], [1555, 1300], [1518, 1220]]},
                ],
                "bridges": [
                    {"pts": [[1688, 1375], [1688, 1392]], "style": "tram",  "label": "诺拉电车石桥"},
                    {"pts": [[1762, 1355], [1762, 1372]], "style": "stone", "label": "峡门公路桥"},
                    {"pts": [[1612, 1366], [1612, 1390]], "style": "dam",   "label": "R7 科瓦河口水坝(新建)"},
                ],
                "markers": [
                    {"x": 1762, "y": 1350, "kind": "energy", "label": "塔沃高压变电站"},
                    {"x": 1636, "y": 1532, "kind": "port",   "label": "韦斯塔深水港"},
                    {"x": 1540, "y": 1426, "kind": "ind",    "label": "奥克托克储煤码"},
                ],
            },
        },

        # =====================================================================
        # 06: 250–200年前 (丙烷合成跃升 + 电气铁道网 + 建R08中央公园)
        # =====================================================================
        {
            "id": "06",
            "years": "250 — 200年前",
            "title": "丙烷合成跃升、电气铁道网与中央公园",
            "regional_plate": "11",
            "local_plate": "12",
            "use_modern": False,
            "tech_phase": "大跃升 · 丙烷与电铁",
            "regional_summary": [
                "无油文明迎来决定性跃升：索维克攻克煤气催化合成加压液化丙烷（沸点-42℃，严冬不结蜡），成为雪车、破冰船与民用主力燃料。",
                "依托充沛水电全面铺开电气化铁路网：东通索维克与纳伦、南越门塔垭口至布拉瓦、西穿米伦/卢马直抵图外西大陆粮林腹地！",
                "莫里克深矿首次发现富锂与镍矿，纳伦港造出全区首批丙烷动力破冰商船，大幅延长北湾通航季。"
            ],
            "local_summary": [
                "城市全力扩张覆盖几乎整片台地！东峡口改建双层铁路桥，电气铁路贴东崖南下直通科维克南站与韦斯塔深水港。",
                "面对激增人口与工厂烟尘，市政在北城核心（区域8）辟出大片绿地“中央公园”，同时修通横穿公园的“穿心横街”以便东西通行。",
                "索拉南岸建成首座液化丙烷合成灌装厂，银白球罐矗立河畔；河口水坝（R7）加宽堤道并接通轻轨支线。"
            ],
            "regional": {
                "settlements": [
                    {"id": "Kovik",  "name": "Kovik 科维克", "tier": "capital"},
                    {"id": "Oktok",  "name": "Oktok 港屿",   "tier": "town"},
                    {"id": "Naren",  "name": "Naren 破冰港", "tier": "city"},
                    {"id": "Keln",   "name": "Keln 凯尔恩",  "tier": "town"},
                    {"id": "Torsik", "name": "Torsik 托尔西克", "tier": "town"},
                    {"id": "Sovik",  "name": "Sovik 丙烷港", "tier": "city"},
                    {"id": "Tavo",   "name": "Tavo 水电枢纽", "tier": "town"},
                    {"id": "Serik",  "name": "Serik 塞里克", "tier": "town"},
                    {"id": "Lomik",  "name": "Lomik 洛米克", "tier": "town"},
                    {"id": "Morik",  "name": "Morik 煤锂矿", "tier": "town"},
                    {"id": "Dornak", "name": "Dornak 多尔纳克", "tier": "town"},
                    {"id": "Brava",  "name": "Brava 布拉瓦", "tier": "city"},
                    {"id": "Menta",  "name": "Menta 铁水站", "tier": "town"},
                    {"id": "Rovik",  "name": "Rovik 罗维克", "tier": "town"},
                    {"id": "Miren",  "name": "Miren 米伦",   "tier": "town"},
                    {"id": "Luma",   "name": "Luma 卢马",    "tier": "town"},
                    {"id": "Vira",   "name": "Vira 维拉谷",  "tier": "town"},
                    {"id": "Norik",  "name": "Norik 诺里克", "tier": "town"},
                    {"id": "Kastok", "name": "Kastok 卡斯托克", "tier": "town"},
                    {"id": "Skala",  "name": "Skala 矿电镇", "tier": "town"},
                    {"id": "Velor",  "name": "Velor 韦洛尔", "tier": "town"},
                ],
                "urban_zones": [
                    {"x": 1688, "y": 1385, "rx": 125, "ry": 148},
                    {"x": 2657, "y": 1023, "rx": 92,  "ry": 75},
                    {"x": 1817, "y": 2657, "rx": 96,  "ry": 75},
                    {"x": 1976, "y": 465,  "rx": 65,  "ry": 55},
                ],
                "land_zones": [
                    {"kind": "farm", "centers": [[2500, 560, 195, 145], [1820, 2630, 145, 95], [390, 2060, 185, 165], [530, 2390, 145, 125], [490, 520, 175, 135]], "max_elev": 275, "max_slope": 12},
                ],
                "land_routes": [
                    {"from": "Kovik",  "to": "Tavo",   "type": "rail"},
                    {"from": "Tavo",   "to": "Sovik",  "type": "rail"},
                    {"from": "Sovik",  "to": "Torsik", "type": "rail"},
                    {"from": "Torsik", "to": "Naren",  "type": "rail"},
                    {"from": "Kovik",  "to": "Serik",  "type": "road"},
                    {"from": "Serik",  "to": "Morik",  "type": "rail"},
                    {"from": "Morik",  "to": "Dornak", "type": "rail"},
                    {"from": "Serik",  "to": "Lomik",  "type": "road"},
                    {"from": "Menta",  "to": "Brava",  "type": "rail"},
                    {"from": "Brava",  "to": "Rovik",  "type": "rail"},
                    {"from": "Rovik",  "to": "Miren",  "type": "rail"},
                    {"from": "Miren",  "to": "Luma",   "type": "rail"},
                    {"from": "Luma",   "to": "WestS",  "type": "rail"},
                    {"from": "Luma",   "to": "Vira",   "type": "road"},
                    {"from": "Vira",   "to": "Norik",  "type": "road"},
                    {"from": "Norik",  "to": "WestN",  "type": "road"},
                    {"from": "Norik",  "to": "Kastok", "type": "road"},
                    {"from": "Kastok", "to": "Keln",   "type": "road"},
                    {"from": "Velor",  "to": "Skala",  "type": "road"},
                ],
                "water_routes": [
                    {"from": "Kovik",  "to": "Oktok",  "type": "inland"},
                    {"from": "Oktok",  "to": "Naren",  "type": "inland", "waypoints": [[1585, 1080], [1760, 640]]},
                    {"from": "Oktok",  "to": "Keln",   "type": "inland", "waypoints": [[1525, 1040], [1440, 610]]},
                    {"from": "Oktok",  "to": "Menta",  "type": "inland", "waypoints": [[1585, 1890]]},
                    {"from": "Oktok",  "to": "Velor",  "type": "inland", "waypoints": [[1510, 1750]]},
                    {"from": "Naren",  "to": "Sovik",  "type": "ocean",  "waypoints": [[2350, 210], [2860, 560]]},
                    {"from": "Sovik",  "to": "Lomik",  "type": "ocean",  "waypoints": [[2875, 1340]]},
                    {"from": "Lomik",  "to": "Dornak", "type": "ocean",  "waypoints": [[2925, 1980]]},
                    {"from": "Dornak", "to": "Brava",  "type": "ocean",  "waypoints": [[2450, 2890]]},
                    {"from": "Brava",  "to": "Rovik",  "type": "ocean",  "waypoints": [[1480, 2860]]},
                    {"from": "Keln",   "to": "Kastok", "type": "ocean",  "waypoints": [[1120, 210]]},
                ],
                "industries": [
                    {"x": 2657, "y": 1023, "cat": "propane", "tag": "索维克煤制丙烷厂"},
                    {"x": 2208, "y": 1037, "cat": "hydro",   "tag": "塔沃梯级水电"},
                    {"x": 2110, "y": 2223, "cat": "mining",  "tag": "莫里克煤镍锂矿"},
                    {"x": 1976, "y": 465,  "cat": "fish",    "tag": "丙烷破冰船厂"},
                    {"x": 1634, "y": 2249, "cat": "transit", "tag": "门塔电气铁水联运"},
                ],
            },
            "local": {
                "has_dam": True,
                "has_central_lake": False,
                "zones": [
                    {"kind": "oldtown", "poly": [[1622, 1344], [1748, 1344], [1750, 1372], [1622, 1374]], "label": "诺拉老城商业带"},
                    {"kind": "park",    "poly": [[1644, 1300], [1728, 1300], [1728, 1352], [1644, 1352]], "label": "中央公园(R8初建)"},
                    {"kind": "grid",    "poly": [[1616, 1216], [1754, 1216], [1754, 1302], [1616, 1302]], "label": "北城大扩张格网"},
                    {"kind": "propane", "poly": [[1628, 1392], [1748, 1392], [1742, 1468], [1626, 1466]], "label": "索拉丙烷合成厂"},
                    {"kind": "port",    "poly": [[1602, 1496], [1672, 1496], [1670, 1558], [1602, 1558]], "label": "韦斯塔铁水大港"},
                    {"kind": "ind",     "poly": [[1700, 1510], [1760, 1510], [1758, 1548], [1700, 1548]], "label": "科拉钢船厂"},
                    {"kind": "ind",     "poly": [[1504, 1394], [1570, 1394], [1570, 1462], [1504, 1462]], "label": "奥克托克燃料储栈"},
                ],
                "paths": [
                    {"type": "tram", "pts": RD_CENTRAL_SPINE},
                    {"type": "road", "pts": RD_NORTH_RING},
                    {"type": "road", "pts": RD_CROSS_R08},
                    {"type": "road", "pts": RD_DAM_CAUSEWAY},
                    {"type": "rail", "pts": RD_EAST_RAIL},
                    {"type": "road", "pts": RD_KORA_BRANCH},
                ],
                "ferries": [
                    {"pts": [[1635, 1548], [1575, 1548], [1535, 1592]]},
                    {"pts": [[1614, 1348], [1555, 1300], [1518, 1220]]},
                ],
                "bridges": [
                    {"pts": [[1688, 1375], [1688, 1392]], "style": "tram", "label": "诺拉电车桥"},
                    {"pts": [[1762, 1355], [1762, 1372]], "style": "rail", "label": "东峡双层铁路桥"},
                    {"pts": [[1612, 1366], [1612, 1390]], "style": "dam",  "label": "R7 河口水坝堤道"},
                ],
                "markers": [
                    {"x": 1682, "y": 1460, "kind": "rail",    "label": "科维克电气南站"},
                    {"x": 1686, "y": 1326, "kind": "park",    "label": "中央公园(R8)"},
                    {"x": 1666, "y": 1418, "kind": "propane", "label": "科瓦丙烷罐区"},
                    {"x": 1636, "y": 1532, "kind": "port",    "label": "韦斯塔铁水港"},
                ],
            },
        },

        # =====================================================================
        # 07: 200–150年前 (海陆封锁战乱与技术倒退)
        # =====================================================================
        {
            "id": "07",
            "years": "200 — 150年前",
            "title": "北洋争端封锁与高寒工业倒退",
            "regional_plate": "13",
            "local_plate": "14",
            "use_modern": False,
            "tech_phase": "显著倒退 · 战乱封锁",
            "regional_summary": [
                "因外洋渔矿税权与西陆商道摩擦，爆发持续二十余年的“北洋煤铁争端”，索维克与布拉瓦遭外洋封锁，西陆铜粮补给中断。",
                "塔沃与斯卡拉高压输电线屡遭破坏及极端冻雨压断，触发明显技术倒退：电气铁道被迫部分退回燃煤/木煤气机车，电池研发停摆。",
                "流民涌入避风的科维克与门塔，军工需求反倒迫使城郊仓促扩张出大片粗放工棚与防御工事。"
            ],
            "local_summary": [
                "为防外海舰船突入河口，R7 河口水坝被浇筑加高为厚重钢筋混凝土战备堤坝，彻底阻断天然潮汐与洄游鱼道。",
                "中央公园（R8）局部被征作应急煤堆与防空棚，穿心横街车马拥堵失修；奥克托克屿（R12）建成海防炮台与重油替代丙烷地下库。",
                "战时人口涌入让北城与南岸违章工坊无序外溢至东坡脚下，城市虽继续扩张但品质跌入谷底。"
            ],
            "regional": {
                "settlements": [
                    {"id": "Kovik",  "name": "Kovik 科维克", "tier": "capital"},
                    {"id": "Oktok",  "name": "Oktok 要塞屿", "tier": "town"},
                    {"id": "Naren",  "name": "Naren 军港",   "tier": "city"},
                    {"id": "Keln",   "name": "Keln 封锁哨",  "tier": "town"},
                    {"id": "Torsik", "name": "Torsik 托尔西克", "tier": "town"},
                    {"id": "Sovik",  "name": "Sovik 受损港", "tier": "city"},
                    {"id": "Tavo",   "name": "Tavo 受损坝",  "tier": "town"},
                    {"id": "Serik",  "name": "Serik 塞里克", "tier": "town"},
                    {"id": "Lomik",  "name": "Lomik 洛米克", "tier": "town"},
                    {"id": "Morik",  "name": "Morik 军矿",   "tier": "town"},
                    {"id": "Dornak", "name": "Dornak 多尔纳克", "tier": "town"},
                    {"id": "Brava",  "name": "Brava 布拉瓦", "tier": "city"},
                    {"id": "Menta",  "name": "Menta 门塔关", "tier": "town"},
                    {"id": "Rovik",  "name": "Rovik 罗维克", "tier": "town"},
                    {"id": "Miren",  "name": "Miren 米伦",   "tier": "town"},
                    {"id": "Luma",   "name": "Luma 卢马",    "tier": "town"},
                    {"id": "Vira",   "name": "Vira 维拉谷",  "tier": "town"},
                    {"id": "Norik",  "name": "Norik 诺里克", "tier": "town"},
                    {"id": "Kastok", "name": "Kastok 哨站",  "tier": "town"},
                    {"id": "Skala",  "name": "Skala 停产矿", "tier": "village"},
                    {"id": "Velor",  "name": "Velor 韦洛尔", "tier": "town"},
                ],
                "urban_zones": [
                    {"x": 1688, "y": 1385, "rx": 138, "ry": 158},
                    {"x": 2657, "y": 1023, "rx": 86,  "ry": 72},
                    {"x": 1817, "y": 2657, "rx": 92,  "ry": 72},
                ],
                "land_zones": [
                    {"kind": "farm", "centers": [[2500, 560, 175, 130], [1820, 2630, 130, 90], [390, 2060, 155, 140], [530, 2390, 135, 115]], "max_elev": 265, "max_slope": 11},
                ],
                "land_routes": [
                    {"from": "Kovik",  "to": "Tavo",   "type": "road"},
                    {"from": "Tavo",   "to": "Sovik",  "type": "road"},
                    {"from": "Sovik",  "to": "Torsik", "type": "road"},
                    {"from": "Torsik", "to": "Naren",  "type": "road"},
                    {"from": "Kovik",  "to": "Serik",  "type": "road"},
                    {"from": "Serik",  "to": "Morik",  "type": "rail"},
                    {"from": "Morik",  "to": "Dornak", "type": "rail"},
                    {"from": "Serik",  "to": "Lomik",  "type": "road"},
                    {"from": "Menta",  "to": "Brava",  "type": "rail"},
                    {"from": "Brava",  "to": "Rovik",  "type": "road"},
                    {"from": "Rovik",  "to": "Miren",  "type": "road"},
                    {"from": "Miren",  "to": "Luma",   "type": "road"},
                    {"from": "Luma",   "to": "Vira",   "type": "sled"},
                    {"from": "Vira",   "to": "Norik",  "type": "sled"},
                    {"from": "Norik",  "to": "Kastok", "type": "sled"},
                    {"from": "Velor",  "to": "Skala",  "type": "sled"},
                ],
                "water_routes": [
                    {"from": "Kovik",  "to": "Oktok",  "type": "inland"},
                    {"from": "Oktok",  "to": "Naren",  "type": "inland", "waypoints": [[1585, 1080], [1760, 640]]},
                    {"from": "Oktok",  "to": "Menta",  "type": "inland", "waypoints": [[1585, 1890]]},
                    {"from": "Oktok",  "to": "Velor",  "type": "inland", "waypoints": [[1510, 1750]]},
                ],
                "industries": [
                    {"x": 2208, "y": 1037, "cat": "energy",  "tag": "电网受损退回烧煤"},
                    {"x": 2110, "y": 2223, "cat": "mining",  "tag": "战时煤铁赶采"},
                    {"x": 2657, "y": 1023, "cat": "propane", "tag": "丙烷产能减半"},
                    {"x": 1976, "y": 465,  "cat": "transit", "tag": "北湾封锁线"},
                ],
            },
            "local": {
                "has_dam": True,
                "has_central_lake": False,
                "zones": [
                    {"kind": "oldtown", "poly": [[1618, 1342], [1752, 1342], [1754, 1372], [1618, 1374]], "label": "老城战时拥挤街"},
                    {"kind": "park",    "poly": [[1648, 1304], [1724, 1304], [1724, 1348], [1648, 1348]], "label": "中央公园(战时缩水)"},
                    {"kind": "grid",    "poly": [[1612, 1212], [1758, 1212], [1758, 1304], [1612, 1304]], "label": "北城棚户扩张区"},
                    {"kind": "propane", "poly": [[1624, 1392], [1752, 1392], [1746, 1474], [1622, 1472]], "label": "索拉战备煤气厂"},
                    {"kind": "port",    "poly": [[1602, 1494], [1674, 1494], [1672, 1560], [1602, 1560]], "label": "韦斯塔军运港"},
                    {"kind": "ind",     "poly": [[1698, 1508], [1762, 1508], [1760, 1550], [1698, 1550]], "label": "科拉战备船厂"},
                    {"kind": "ind",     "poly": [[1502, 1392], [1572, 1392], [1572, 1464], [1502, 1464]], "label": "奥克托克海防储库"},
                ],
                "paths": [
                    {"type": "tram", "pts": RD_CENTRAL_SPINE},
                    {"type": "road", "pts": RD_NORTH_RING},
                    {"type": "road", "pts": RD_CROSS_R08},
                    {"type": "road", "pts": RD_DAM_CAUSEWAY},
                    {"type": "rail", "pts": RD_EAST_RAIL},
                    {"type": "road", "pts": RD_KORA_BRANCH},
                ],
                "ferries": [
                    {"pts": [[1635, 1548], [1575, 1548], [1535, 1592]]},
                ],
                "bridges": [
                    {"pts": [[1688, 1375], [1688, 1392]], "style": "tram", "label": "诺拉石桥(限载)"},
                    {"pts": [[1762, 1355], [1762, 1372]], "style": "rail", "label": "东峡战备铁路桥"},
                    {"pts": [[1612, 1366], [1612, 1390]], "style": "dam",  "label": "R7 加高混凝土防潮坝"},
                ],
                "markers": [
                    {"x": 1682, "y": 1460, "kind": "rail",    "label": "南站(退回煤机车)"},
                    {"x": 1686, "y": 1326, "kind": "park",    "label": "中央公园应急煤堆"},
                    {"x": 1540, "y": 1426, "kind": "ind",     "label": "奥克托克炮台气库"},
                ],
            },
        },

        # =====================================================================
        # 08: 150–100年前 (战后复兴 + 百年主干道与规划定型!)
        # =====================================================================
        {
            "id": "08",
            "years": "150 — 100年前",
            "title": "战后复兴、电池化工与百年主干道定型",
            "regional_plate": "15",
            "local_plate": "16",
            "use_modern": False,
            "tech_phase": "复兴跃升 · 电池与热网",
            "regional_summary": [
                "和平恢复后迎来全面复兴：西大陆南北双电气干线（经卢马与诺里克）全线复电并西延出图，修复塔沃与斯卡拉水电骨干网。",
                "东岸洛米克依托莫里克锂镍矿与海盐化工崛起为高寒镍锂蓄电池制造港；索维克重建高效生物质+煤炭丙烷合成总厂。",
                "全境进入高速扩张期：内海及三面外洋全面启用丙烷—电池混动破冰商船，中央水下暗滩布设首批深海防撞灯标。"
            ],
            "local_summary": [
                "科维克颁布影响深远的《百年城建总纲》，正式定型五大主干道：中轴电车大道、北环干道、东峡铁路与东坡干道、中央公园穿心横街、R7水坝堤道。",
                "科拉岬拆船厂改建区域热电联产总站，铺设全城首条集中供热主干管（Hot-Main），余热融雪让主街冬季畅行无冰。",
                "中央公园（R8）修复为规整的市民草坪广场，四周街坊全部铺满四五层防风砖石院落，奠定“50–20年前沿用百年规划”的骨架！"
            ],
            "regional": {
                "settlements": [
                    {"id": "Kovik",  "name": "Kovik 科维克", "tier": "capital"},
                    {"id": "Oktok",  "name": "Oktok 燃料岛", "tier": "town"},
                    {"id": "Naren",  "name": "Naren 纳伦港", "tier": "city"},
                    {"id": "Keln",   "name": "Keln 凯尔恩",  "tier": "town"},
                    {"id": "Torsik", "name": "Torsik 托尔西克", "tier": "town"},
                    {"id": "Sovik",  "name": "Sovik 丙烷都", "tier": "city"},
                    {"id": "Tavo",   "name": "Tavo 梯级水电", "tier": "town"},
                    {"id": "Serik",  "name": "Serik 塞里克", "tier": "town"},
                    {"id": "Lomik",  "name": "Lomik 电池港", "tier": "city"},
                    {"id": "Morik",  "name": "Morik 锂镍矿", "tier": "town"},
                    {"id": "Dornak", "name": "Dornak 多尔纳克", "tier": "town"},
                    {"id": "Brava",  "name": "Brava 布拉瓦", "tier": "city"},
                    {"id": "Menta",  "name": "Menta 门塔关", "tier": "town"},
                    {"id": "Rovik",  "name": "Rovik 罗维克", "tier": "town"},
                    {"id": "Miren",  "name": "Miren 米伦",   "tier": "town"},
                    {"id": "Luma",   "name": "Luma 卢马",    "tier": "town"},
                    {"id": "Vira",   "name": "Vira 维拉谷",  "tier": "town"},
                    {"id": "Norik",  "name": "Norik 诺里克", "tier": "town"},
                    {"id": "Kastok", "name": "Kastok 卡斯托克", "tier": "town"},
                    {"id": "Skala",  "name": "Skala 铜铀矿", "tier": "town"},
                    {"id": "Velor",  "name": "Velor 韦洛尔", "tier": "town"},
                ],
                "urban_zones": [
                    {"x": 1688, "y": 1385, "rx": 148, "ry": 168},
                    {"x": 2657, "y": 1023, "rx": 105, "ry": 82},
                    {"x": 2666, "y": 1646, "rx": 82,  "ry": 65},
                    {"x": 1817, "y": 2657, "rx": 105, "ry": 80},
                    {"x": 1976, "y": 465,  "rx": 74,  "ry": 62},
                ],
                "land_zones": [
                    {"kind": "farm", "centers": [[2500, 560, 200, 150], [1820, 2630, 145, 95], [390, 2060, 195, 175], [530, 2390, 150, 130], [490, 520, 185, 140]], "max_elev": 280, "max_slope": 12},
                ],
                "land_routes": [
                    {"from": "Kovik",  "to": "Tavo",   "type": "rail"},
                    {"from": "Tavo",   "to": "Sovik",  "type": "rail"},
                    {"from": "Sovik",  "to": "Torsik", "type": "rail"},
                    {"from": "Torsik", "to": "Naren",  "type": "rail"},
                    {"from": "Sovik",  "to": "Lomik",  "type": "rail"},
                    {"from": "Kovik",  "to": "Serik",  "type": "road"},
                    {"from": "Serik",  "to": "Morik",  "type": "rail"},
                    {"from": "Morik",  "to": "Dornak", "type": "rail"},
                    {"from": "Serik",  "to": "Lomik",  "type": "road"},
                    {"from": "Menta",  "to": "Brava",  "type": "rail"},
                    {"from": "Brava",  "to": "Rovik",  "type": "rail"},
                    {"from": "Rovik",  "to": "Miren",  "type": "rail"},
                    {"from": "Miren",  "to": "Luma",   "type": "rail"},
                    {"from": "Luma",   "to": "WestS",  "type": "rail"},
                    {"from": "Luma",   "to": "Vira",   "type": "rail"},
                    {"from": "Vira",   "to": "Norik",  "type": "rail"},
                    {"from": "Norik",  "to": "WestN",  "type": "rail"},
                    {"from": "Norik",  "to": "Kastok", "type": "road"},
                    {"from": "Kastok", "to": "Keln",   "type": "road"},
                    {"from": "Velor",  "to": "Skala",  "type": "road"},
                ],
                "water_routes": [
                    {"from": "Kovik",  "to": "Oktok",  "type": "inland"},
                    {"from": "Oktok",  "to": "Naren",  "type": "inland", "waypoints": [[1585, 1080], [1760, 640]]},
                    {"from": "Oktok",  "to": "Keln",   "type": "inland", "waypoints": [[1525, 1040], [1440, 610]]},
                    {"from": "Oktok",  "to": "Menta",  "type": "inland", "waypoints": [[1585, 1890]]},
                    {"from": "Oktok",  "to": "Velor",  "type": "inland", "waypoints": [[1510, 1750]]},
                    {"from": "Naren",  "to": "Sovik",  "type": "ocean",  "waypoints": [[2350, 210], [2860, 560]]},
                    {"from": "Sovik",  "to": "Lomik",  "type": "ocean",  "waypoints": [[2875, 1340]]},
                    {"from": "Lomik",  "to": "Dornak", "type": "ocean",  "waypoints": [[2925, 1980]]},
                    {"from": "Dornak", "to": "Brava",  "type": "ocean",  "waypoints": [[2450, 2890]]},
                    {"from": "Brava",  "to": "Rovik",  "type": "ocean",  "waypoints": [[1480, 2860]]},
                    {"from": "Keln",   "to": "Kastok", "type": "ocean",  "waypoints": [[1120, 210]]},
                ],
                "industries": [
                    {"x": 2666, "y": 1646, "cat": "battery", "tag": "洛米克寒带电池厂"},
                    {"x": 2657, "y": 1023, "cat": "propane", "tag": "索维克丙烷总厂"},
                    {"x": 2208, "y": 1037, "cat": "hydro",   "tag": "塔沃水电总枢纽"},
                    {"x": 1028, "y": 1719, "cat": "mining",  "tag": "斯卡伦发现铀矿"},
                    {"x": 1599, "y": 1923, "cat": "transit", "tag": "暗滩防撞航标(无岛)"},
                ],
            },
            "local": {
                "has_dam": True,
                "has_central_lake": False,
                "zones": [
                    {"kind": "oldtown", "poly": [[1616, 1348], [1752, 1348], [1754, 1372], [1616, 1374]], "label": "诺拉中心砖石街坊"},
                    {"kind": "park",    "poly": [[1644, 1300], [1728, 1300], [1728, 1352], [1644, 1352]], "label": "中央公园(R8定型)"},
                    {"kind": "grid",    "poly": [[1610, 1210], [1760, 1210], [1760, 1304], [1610, 1304]], "label": "北城百年规划格网"},
                    {"kind": "propane", "poly": [[1620, 1392], [1752, 1392], [1746, 1476], [1618, 1474]], "label": "索拉丙烷与南城坊"},
                    {"kind": "port",    "poly": [[1600, 1492], [1676, 1492], [1674, 1560], [1600, 1560]], "label": "韦斯塔深水枢纽港"},
                    {"kind": "energy",  "poly": [[1698, 1508], [1764, 1508], [1762, 1550], [1698, 1550]], "label": "科拉集中热电总站"},
                    {"kind": "propane", "poly": [[1500, 1390], [1574, 1390], [1574, 1466], [1500, 1466]], "label": "奥克托克丙烷储岛"},
                ],
                "paths": [
                    {"type": "tram", "pts": RD_CENTRAL_SPINE},
                    {"type": "road", "pts": RD_NORTH_RING},
                    {"type": "road", "pts": RD_CROSS_R08},
                    {"type": "road", "pts": RD_DAM_CAUSEWAY},
                    {"type": "road", "pts": RD_EAST_SLOPE_OLD},
                    {"type": "rail", "pts": RD_EAST_RAIL},
                    {"type": "heat", "pts": RD_HEAT_MAIN},
                    {"type": "road", "pts": RD_KORA_BRANCH},
                ],
                "ferries": [
                    {"pts": [[1635, 1550], [1575, 1550], [1535, 1592]]},
                    {"pts": [[1614, 1346], [1555, 1295], [1518, 1215]]},
                ],
                "bridges": [
                    {"pts": [[1688, 1375], [1688, 1392]], "style": "tram", "label": "诺拉电车桥(沿用)"},
                    {"pts": [[1762, 1355], [1762, 1372]], "style": "rail", "label": "东峡铁路桥(沿用)"},
                    {"pts": [[1612, 1366], [1612, 1390]], "style": "dam",  "label": "R7 水坝车行堤道"},
                ],
                "markers": [
                    {"x": 1682, "y": 1460, "kind": "rail",    "label": "科维克南站"},
                    {"x": 1686, "y": 1326, "kind": "park",    "label": "中央公园(穿心横街)"},
                    {"x": 1732, "y": 1528, "kind": "energy",  "label": "科拉热电总站"},
                    {"x": 1540, "y": 1426, "kind": "propane", "label": "奥克托克丙烷罐群"},
                ],
            },
        },

        # =====================================================================
        # 09: 100–50年前 (核能与夏阳合成甲烷跃升 + 冰灾火警震荡 + 扩张封顶)
        # =====================================================================
        {
            "id": "09",
            "years": "100 — 50年前",
            "title": "核热与夏阳甲烷首跃、冰火事故与扩张极盛",
            "regional_plate": "17",
            "local_plate": "18",
            "use_modern": False,
            "tech_phase": "跃升→事故缓建",
            "regional_summary": [
                "塞里克浅煤枯竭与极夜缺电催生双能源跃升：科拉岬建成全区首座民用核能热电联产机组，托尔西克与卢马（R16）首试“夏季光伏制合成甲烷”储冬！",
                "约75年前遭遇特大冻雨压垮主网+奥克托克丙烷罐区起火事故，引发15年安全停滞（核电缓建、燃料储运全面立法整改）。",
                "虽经震荡，300–50年前大扩张仍达历史顶峰：城镇建成区铺满科维克台地、索维克与布拉瓦，内海北湾建成跨海峡公路通道。"
            ],
            "local_summary": [
                "科维克台地建成率飙至95%以上，扩张达极限！核能余热并入全城融雪热网，北城与南岸满铺六七层耐寒集合住宅。",
                "为疏解港口与丙烷厂重载卡车，沿索拉南岸硬生生架起“南岸高架货运快道”，割裂老街与河岸景观（为日后拆除埋下伏笔）。",
                "奥克托克丙烷爆炸事故后，重型气罐逐步外迁至外海浮船与陆上岩洞，岛上留下一片半废弃工业罐基。"
            ],
            "regional": {
                "settlements": [
                    {"id": "Kovik",  "name": "Kovik 科维克", "tier": "capital"},
                    {"id": "Oktok",  "name": "Oktok 整顿屿", "tier": "town"},
                    {"id": "Naren",  "name": "Naren 纳伦港", "tier": "city"},
                    {"id": "Keln",   "name": "Keln 凯尔恩",  "tier": "town"},
                    {"id": "Torsik", "name": "Torsik 光伏原", "tier": "city"},
                    {"id": "Sovik",  "name": "Sovik 索维克", "tier": "city"},
                    {"id": "Tavo",   "name": "Tavo 抽蓄水电", "tier": "town"},
                    {"id": "Serik",  "name": "Serik 塞里克", "tier": "town"},
                    {"id": "Lomik",  "name": "Lomik 电池港", "tier": "city"},
                    {"id": "Morik",  "name": "Morik 锂铀矿", "tier": "town"},
                    {"id": "Dornak", "name": "Dornak 多尔纳克", "tier": "town"},
                    {"id": "Brava",  "name": "Brava 布拉瓦", "tier": "city"},
                    {"id": "Menta",  "name": "Menta 门塔关", "tier": "town"},
                    {"id": "Rovik",  "name": "Rovik 罗维克", "tier": "town"},
                    {"id": "Miren",  "name": "Miren 米伦",   "tier": "town"},
                    {"id": "Luma",   "name": "Luma 甲烷湖",  "tier": "town"},
                    {"id": "Vira",   "name": "Vira 维拉谷",  "tier": "town"},
                    {"id": "Norik",  "name": "Norik 诺里克", "tier": "town"},
                    {"id": "Kastok", "name": "Kastok 卡斯托克", "tier": "town"},
                    {"id": "Skala",  "name": "Skala 铀矿",   "tier": "town"},
                    {"id": "Velor",  "name": "Velor 韦洛尔", "tier": "town"},
                ],
                "urban_zones": [
                    {"x": 1688, "y": 1385, "rx": 162, "ry": 182},
                    {"x": 2657, "y": 1023, "rx": 115, "ry": 92},
                    {"x": 2666, "y": 1646, "rx": 92,  "ry": 74},
                    {"x": 1817, "y": 2657, "rx": 118, "ry": 88},
                    {"x": 1976, "y": 465,  "rx": 82,  "ry": 68},
                ],
                "land_zones": [
                    {"kind": "farm",  "centers": [[1820, 2630, 145, 95], [530, 2390, 150, 130], [490, 520, 185, 140]], "max_elev": 280, "max_slope": 12},
                    {"kind": "solar", "centers": [[2520, 540, 165, 125], [375, 2000, 135, 120]], "max_elev": 280, "max_slope": 10},
                ],
                "land_routes": [
                    {"from": "Kovik",  "to": "Tavo",   "type": "rail"},
                    {"from": "Tavo",   "to": "Sovik",  "type": "rail"},
                    {"from": "Sovik",  "to": "Torsik", "type": "rail"},
                    {"from": "Torsik", "to": "Naren",  "type": "rail"},
                    {"from": "Sovik",  "to": "Lomik",  "type": "rail"},
                    {"from": "Lomik",  "to": "Dornak", "type": "rail"},
                    {"from": "Kovik",  "to": "Serik",  "type": "express"},
                    {"from": "Serik",  "to": "Morik",  "type": "rail"},
                    {"from": "Morik",  "to": "Dornak", "type": "rail"},
                    {"from": "Menta",  "to": "Brava",  "type": "rail"},
                    {"from": "Brava",  "to": "Rovik",  "type": "rail"},
                    {"from": "Rovik",  "to": "Miren",  "type": "rail"},
                    {"from": "Miren",  "to": "Luma",   "type": "rail"},
                    {"from": "Luma",   "to": "WestS",  "type": "rail"},
                    {"from": "Luma",   "to": "Vira",   "type": "rail"},
                    {"from": "Vira",   "to": "Norik",  "type": "rail"},
                    {"from": "Norik",  "to": "WestN",  "type": "rail"},
                    {"from": "Norik",  "to": "Kastok", "type": "road"},
                    {"from": "Kastok", "to": "Keln",   "type": "road"},
                    {"from": "Velor",  "to": "Skala",  "type": "road"},
                ],
                "water_routes": [
                    {"from": "Kovik",  "to": "Oktok",  "type": "inland"},
                    {"from": "Oktok",  "to": "Naren",  "type": "inland", "waypoints": [[1585, 1080], [1760, 640]]},
                    {"from": "Oktok",  "to": "Keln",   "type": "inland", "waypoints": [[1525, 1040], [1440, 610]]},
                    {"from": "Oktok",  "to": "Menta",  "type": "inland", "waypoints": [[1585, 1890]]},
                    {"from": "Oktok",  "to": "Velor",  "type": "inland", "waypoints": [[1510, 1750]]},
                    {"from": "Naren",  "to": "Sovik",  "type": "ocean",  "waypoints": [[2350, 210], [2860, 560]]},
                    {"from": "Sovik",  "to": "Lomik",  "type": "ocean",  "waypoints": [[2875, 1340]]},
                    {"from": "Lomik",  "to": "Dornak", "type": "ocean",  "waypoints": [[2925, 1980]]},
                    {"from": "Dornak", "to": "Brava",  "type": "ocean",  "waypoints": [[2450, 2890]]},
                    {"from": "Brava",  "to": "Rovik",  "type": "ocean",  "waypoints": [[1480, 2860]]},
                    {"from": "Keln",   "to": "Kastok", "type": "ocean",  "waypoints": [[1120, 210]]},
                ],
                "industries": [
                    {"x": 1732, "y": 1528, "cat": "nuclear", "tag": "科拉首座核热电"},
                    {"x": 2518, "y": 558,  "cat": "solar",   "tag": "夏阳光伏合成甲烷"},
                    {"x": 373,  "y": 1997, "cat": "solar",   "tag": "卢马光伏储甲烷"},
                    {"x": 2666, "y": 1646, "cat": "battery", "tag": "洛米克电池扩产"},
                    {"x": 2657, "y": 1023, "cat": "propane", "tag": "丙烷安全整顿"},
                ],
            },
            "local": {
                "has_dam": True,
                "has_central_lake": False,
                "zones": [
                    {"kind": "oldtown", "poly": [[1614, 1346], [1754, 1346], [1756, 1372], [1614, 1374]], "label": "诺拉高密中心区"},
                    {"kind": "park",    "poly": [[1644, 1300], [1728, 1300], [1728, 1350], [1644, 1350]], "label": "中央公园(R8)"},
                    {"kind": "grid",    "poly": [[1606, 1206], [1764, 1206], [1764, 1304], [1606, 1304]], "label": "北城满铺扩张区"},
                    {"kind": "grid",    "poly": [[1614, 1392], [1756, 1392], [1750, 1484], [1612, 1482]], "label": "南岸满铺居住工区"},
                    {"kind": "port",    "poly": [[1598, 1490], [1678, 1490], [1676, 1562], [1598, 1562]], "label": "韦斯塔深水货运港"},
                    {"kind": "nuclear", "poly": [[1696, 1506], [1766, 1506], [1764, 1552], [1696, 1552]], "label": "科拉核热电联产厂"},
                    {"kind": "ind",     "poly": [[1500, 1390], [1574, 1390], [1574, 1466], [1500, 1466]], "label": "奥克托克退罐工业岛"},
                ],
                "paths": [
                    {"type": "tram",    "pts": RD_CENTRAL_SPINE},
                    {"type": "road",    "pts": RD_NORTH_RING},
                    {"type": "road",    "pts": RD_CROSS_R08},
                    {"type": "road",    "pts": RD_DAM_CAUSEWAY},
                    {"type": "road",    "pts": RD_EAST_SLOPE_OLD},
                    {"type": "express", "pts": RD_SOUTH_VIADUCT},
                    {"type": "rail",    "pts": RD_EAST_RAIL},
                    {"type": "heat",    "pts": RD_HEAT_MAIN},
                    {"type": "road",    "pts": RD_KORA_BRANCH},
                ],
                "ferries": [
                    {"pts": [[1635, 1550], [1575, 1550], [1535, 1592]]},
                    {"pts": [[1614, 1346], [1555, 1295], [1518, 1215]]},
                ],
                "bridges": [
                    {"pts": [[1688, 1375], [1688, 1392]], "style": "tram", "label": "诺拉电车桥(沿用)"},
                    {"pts": [[1762, 1355], [1762, 1372]], "style": "rail", "label": "东峡铁路桥(沿用)"},
                    {"pts": [[1612, 1366], [1612, 1390]], "style": "dam",  "label": "R7 河口水坝堤道"},
                ],
                "markers": [
                    {"x": 1682, "y": 1460, "kind": "rail",    "label": "科维克总站"},
                    {"x": 1686, "y": 1326, "kind": "park",    "label": "中央公园(穿心横街)"},
                    {"x": 1732, "y": 1528, "kind": "nuclear", "label": "科拉核热电厂"},
                    {"x": 1685, "y": 1403, "kind": "ind",     "label": "南岸高架货运快道"},
                    {"x": 1540, "y": 1426, "kind": "ind",     "label": "奥克托克事故后腾退"},
                ],
            },
        },

        # =====================================================================
        # 10: 50–40年前 (沿用百年前主干道和规划 + 充分利用中心黄金地段!)
        # =====================================================================
        {
            "id": "10",
            "years": "50 — 40年前",
            "title": "沿用百年路网、黄金核心加密与甲烷探空",
            "regional_plate": "19",
            "local_plate": "20",
            "use_modern": False,
            "tech_phase": "紧凑跃升 · 核电复苏/探空",
            "regional_summary": [
                "震荡后财政审慎，全境停止盲目外拓，转为集约提质：二代模块化核热电获批复建，托尔西克与卢马（R16）夏阳光伏—甲烷岩洞储能成倍扩容。",
                "利用廉价、洁净、高比冲的液化合成甲烷，东南角多尔纳克（Dornak）建成首座极地探空火箭试验场，迈出高纬航天第一步。",
                "门塔通道升级快速复线电铁，内海与北湾全面试行高寒电池客运渡轮；此时内海中央仍无机场岛，仍为-24米水下暗滩。"
            ],
            "local_summary": [
                "进入“50–20年前”新阶段：市政府明确严守150–100年前定型的五大主干道和街坊规划，不再大拆大建外环路，集中财力充分利用中心黄金地段！",
                "环绕中央公园（R8）与中轴电车大道的中心黄金地段拔起玻璃顶恒温商办塔楼、交易所与地下暖廊，容积率翻倍，商业价值达空前高峰。",
                "R7 河口水坝堤道、穿心横街与南岸高架货运快道全部沿用并加装融雪加热板，但早晚高峰拥堵开始显现。"
            ],
            "regional": {
                "settlements": [
                    {"id": "Kovik",  "name": "Kovik 科维克", "tier": "capital"},
                    {"id": "Oktok",  "name": "Oktok 港屿",   "tier": "town"},
                    {"id": "Naren",  "name": "Naren 纳伦港", "tier": "city"},
                    {"id": "Keln",   "name": "Keln 凯尔恩",  "tier": "town"},
                    {"id": "Torsik", "name": "Torsik 光伏城", "tier": "city"},
                    {"id": "Sovik",  "name": "Sovik 索维克", "tier": "city"},
                    {"id": "Tavo",   "name": "Tavo 抽蓄站",  "tier": "town"},
                    {"id": "Serik",  "name": "Serik 塞里克", "tier": "town"},
                    {"id": "Lomik",  "name": "Lomik 电池港", "tier": "city"},
                    {"id": "Morik",  "name": "Morik 锂铀矿", "tier": "town"},
                    {"id": "Dornak", "name": "Dornak 探空场", "tier": "city"},
                    {"id": "Brava",  "name": "Brava 布拉瓦", "tier": "city"},
                    {"id": "Menta",  "name": "Menta 门塔关", "tier": "town"},
                    {"id": "Rovik",  "name": "Rovik 罗维克", "tier": "town"},
                    {"id": "Miren",  "name": "Miren 米伦",   "tier": "town"},
                    {"id": "Luma",   "name": "Luma 甲烷湖",  "tier": "town"},
                    {"id": "Vira",   "name": "Vira 维拉谷",  "tier": "town"},
                    {"id": "Norik",  "name": "Norik 诺里克", "tier": "town"},
                    {"id": "Kastok", "name": "Kastok 测控站", "tier": "town"},
                    {"id": "Skala",  "name": "Skala 铀矿",   "tier": "town"},
                    {"id": "Velor",  "name": "Velor 韦洛尔", "tier": "town"},
                ],
                "urban_zones": [
                    {"x": 1688, "y": 1385, "rx": 162, "ry": 182},
                    {"x": 2657, "y": 1023, "rx": 115, "ry": 92},
                    {"x": 2666, "y": 1646, "rx": 96,  "ry": 78},
                    {"x": 1817, "y": 2657, "rx": 118, "ry": 88},
                ],
                "land_zones": [
                    {"kind": "farm",  "centers": [[1820, 2630, 140, 95], [530, 2390, 145, 125], [490, 520, 180, 135]], "max_elev": 280, "max_slope": 12},
                    {"kind": "solar", "centers": [[2520, 540, 195, 145], [375, 2000, 165, 140]], "max_elev": 285, "max_slope": 11},
                ],
                "land_routes": [
                    {"from": "Kovik",  "to": "Tavo",   "type": "rail"},
                    {"from": "Tavo",   "to": "Sovik",  "type": "rail"},
                    {"from": "Sovik",  "to": "Torsik", "type": "rail"},
                    {"from": "Torsik", "to": "Naren",  "type": "rail"},
                    {"from": "Sovik",  "to": "Lomik",  "type": "rail"},
                    {"from": "Lomik",  "to": "Dornak", "type": "rail"},
                    {"from": "Kovik",  "to": "Serik",  "type": "express"},
                    {"from": "Serik",  "to": "Morik",  "type": "rail"},
                    {"from": "Morik",  "to": "Dornak", "type": "rail"},
                    {"from": "Menta",  "to": "Brava",  "type": "rail"},
                    {"from": "Brava",  "to": "Rovik",  "type": "rail"},
                    {"from": "Rovik",  "to": "Miren",  "type": "rail"},
                    {"from": "Miren",  "to": "Luma",   "type": "rail"},
                    {"from": "Luma",   "to": "WestS",  "type": "rail"},
                    {"from": "Luma",   "to": "Vira",   "type": "rail"},
                    {"from": "Vira",   "to": "Norik",  "type": "rail"},
                    {"from": "Norik",  "to": "WestN",  "type": "rail"},
                    {"from": "Norik",  "to": "Kastok", "type": "express"},
                    {"from": "Kastok", "to": "Keln",   "type": "road"},
                    {"from": "Velor",  "to": "Skala",  "type": "road"},
                ],
                "water_routes": [
                    {"from": "Kovik",  "to": "Oktok",  "type": "inland"},
                    {"from": "Oktok",  "to": "Naren",  "type": "inland", "waypoints": [[1585, 1080], [1760, 640]]},
                    {"from": "Oktok",  "to": "Keln",   "type": "inland", "waypoints": [[1525, 1040], [1440, 610]]},
                    {"from": "Oktok",  "to": "Menta",  "type": "inland", "waypoints": [[1585, 1890]]},
                    {"from": "Oktok",  "to": "Velor",  "type": "inland", "waypoints": [[1510, 1750]]},
                    {"from": "Naren",  "to": "Sovik",  "type": "ocean",  "waypoints": [[2350, 210], [2860, 560]]},
                    {"from": "Sovik",  "to": "Lomik",  "type": "ocean",  "waypoints": [[2875, 1340]]},
                    {"from": "Lomik",  "to": "Dornak", "type": "ocean",  "waypoints": [[2925, 1980]]},
                    {"from": "Dornak", "to": "Brava",  "type": "ocean",  "waypoints": [[2450, 2890]]},
                    {"from": "Brava",  "to": "Rovik",  "type": "ocean",  "waypoints": [[1480, 2860]]},
                    {"from": "Keln",   "to": "Kastok", "type": "ocean",  "waypoints": [[1120, 210]]},
                ],
                "industries": [
                    {"x": 2798, "y": 2327, "cat": "space",   "tag": "甲烷探空火箭场"},
                    {"x": 2518, "y": 558,  "cat": "solar",   "tag": "托尔西克光伏甲烷"},
                    {"x": 373,  "y": 1997, "cat": "solar",   "tag": "卢马岩洞甲烷库"},
                    {"x": 1732, "y": 1528, "cat": "nuclear", "tag": "二代模块化核热电"},
                    {"x": 2666, "y": 1646, "cat": "battery", "tag": "高寒电池渡轮线"},
                ],
            },
            "local": {
                "has_dam": True,
                "has_central_lake": False,
                "zones": [
                    {"kind": "arcade",  "poly": [[1620, 1344], [1748, 1344], [1750, 1372], [1620, 1374]], "label": "中心黄金商贸暖廊"},
                    {"kind": "arcade",  "poly": [[1620, 1286], [1646, 1286], [1646, 1346], [1620, 1346]], "label": "公园西黄金商务带"},
                    {"kind": "arcade",  "poly": [[1726, 1286], [1754, 1286], [1754, 1346], [1726, 1346]], "label": "公园东黄金金融带"},
                    {"kind": "park",    "poly": [[1646, 1300], [1726, 1300], [1726, 1348], [1646, 1348]], "label": "中央公园(R8沿用)"},
                    {"kind": "grid",    "poly": [[1608, 1208], [1762, 1208], [1762, 1290], [1608, 1290]], "label": "北城百年格网更新"},
                    {"kind": "grid",    "poly": [[1614, 1392], [1754, 1392], [1748, 1482], [1612, 1480]], "label": "南岸综合加密区"},
                    {"kind": "port",    "poly": [[1598, 1492], [1676, 1492], [1674, 1560], [1598, 1560]], "label": "韦斯塔深水港"},
                    {"kind": "nuclear", "poly": [[1696, 1506], [1766, 1506], [1764, 1552], [1696, 1552]], "label": "科拉二代核热电"},
                    {"kind": "yard",    "poly": [[1504, 1394], [1570, 1394], [1570, 1462], [1504, 1462]], "label": "奥克托克仓储物流岛"},
                ],
                "paths": [
                    {"type": "tram",    "pts": RD_CENTRAL_SPINE},
                    {"type": "road",    "pts": RD_NORTH_RING},
                    {"type": "road",    "pts": RD_CROSS_R08},
                    {"type": "road",    "pts": RD_DAM_CAUSEWAY},
                    {"type": "road",    "pts": RD_EAST_SLOPE_OLD},
                    {"type": "express", "pts": RD_SOUTH_VIADUCT},
                    {"type": "rail",    "pts": RD_EAST_RAIL},
                    {"type": "heat",    "pts": RD_HEAT_MAIN},
                    {"type": "road",    "pts": RD_KORA_BRANCH},
                ],
                "ferries": [
                    {"pts": [[1635, 1550], [1575, 1550], [1535, 1592]]},
                    {"pts": [[1614, 1346], [1555, 1295], [1518, 1215]]},
                ],
                "bridges": [
                    {"pts": [[1688, 1375], [1688, 1392]], "style": "tram", "label": "诺拉电车桥(百年沿用)"},
                    {"pts": [[1762, 1355], [1762, 1372]], "style": "rail", "label": "东峡铁路桥(百年沿用)"},
                    {"pts": [[1612, 1366], [1612, 1390]], "style": "dam",  "label": "R7 水坝堤道(沿用)"},
                ],
                "markers": [
                    {"x": 1688, "y": 1356, "kind": "civic",   "label": "黄金核心金融暖廊"},
                    {"x": 1686, "y": 1326, "kind": "park",    "label": "中央公园(穿心横街)"},
                    {"x": 1682, "y": 1460, "kind": "rail",    "label": "科维克交通总站"},
                    {"x": 1732, "y": 1528, "kind": "nuclear", "label": "科拉模块化核热电"},
                ],
            },
        },

        # =====================================================================
        # 11: 40–30年前 (技术平台停滞期 + 老路锁死拥堵 + 黄金地段极密化)
        # =====================================================================
        {
            "id": "11",
            "years": "40 — 30年前",
            "title": "电池航天停滞期与百年老路拥堵锁死",
            "regional_plate": "21",
            "local_plate": "22",
            "use_modern": False,
            "tech_phase": "停滞期 · 电池/火箭遇阻",
            "regional_summary": [
                "进入十年技术停滞期：液态电解质电池在-30℃极寒下续航骤减40%，遭遇材料天花板；多尔纳克甲烷火箭连续两次低温阀门故障炸毁发射台，航天计划暂停八年。",
                "高昂的冬季供暖与基建维护支出挤占研发预算，全境无力兴建新干线，只得依靠既有电气铁路与丙烷车队维持运转。",
                "西部米尔千湖湿地（R15）因早年泥炭过度采掘出现水土退化，环保与水利呼声开始抬头。"
            ],
            "local_summary": [
                "继续沿用百年前主干道和规划，黄金中心区见缝插针加建高层商住综合体，中心地价登顶却患上严重“百年老路锁死病”。",
                "R7 河口水坝令下游河道淤塞发臭、坝顶两车道天天堵死；穿心横街把中央公园切成两块噪声孤岛；南岸高架遮蔽历史老街天光。",
                "市民与规划界达成共识：不能再在百年旧壳里硬挤，下一轮必须拆老路、拆水坝、开水面、拓东坡！"
            ],
            "regional": {
                "settlements": [
                    {"id": "Kovik",  "name": "Kovik 科维克", "tier": "capital"},
                    {"id": "Oktok",  "name": "Oktok 港屿",   "tier": "town"},
                    {"id": "Naren",  "name": "Naren 纳伦港", "tier": "city"},
                    {"id": "Keln",   "name": "Keln 凯尔恩",  "tier": "town"},
                    {"id": "Torsik", "name": "Torsik 光伏城", "tier": "city"},
                    {"id": "Sovik",  "name": "Sovik 索维克", "tier": "city"},
                    {"id": "Tavo",   "name": "Tavo 抽蓄站",  "tier": "town"},
                    {"id": "Serik",  "name": "Serik 塞里克", "tier": "town"},
                    {"id": "Lomik",  "name": "Lomik 电池港", "tier": "city"},
                    {"id": "Morik",  "name": "Morik 锂铀矿", "tier": "town"},
                    {"id": "Dornak", "name": "Dornak 停飞场", "tier": "city"},
                    {"id": "Brava",  "name": "Brava 布拉瓦", "tier": "city"},
                    {"id": "Menta",  "name": "Menta 门塔关", "tier": "town"},
                    {"id": "Rovik",  "name": "Rovik 罗维克", "tier": "town"},
                    {"id": "Miren",  "name": "Miren 米伦",   "tier": "town"},
                    {"id": "Luma",   "name": "Luma 甲烷湖",  "tier": "town"},
                    {"id": "Vira",   "name": "Vira 维拉谷",  "tier": "town"},
                    {"id": "Norik",  "name": "Norik 诺里克", "tier": "town"},
                    {"id": "Kastok", "name": "Kastok 测控站", "tier": "town"},
                    {"id": "Skala",  "name": "Skala 铀矿",   "tier": "town"},
                    {"id": "Velor",  "name": "Velor 韦洛尔", "tier": "town"},
                ],
                "urban_zones": [
                    {"x": 1688, "y": 1385, "rx": 162, "ry": 182},
                    {"x": 2657, "y": 1023, "rx": 115, "ry": 92},
                    {"x": 2666, "y": 1646, "rx": 96,  "ry": 78},
                    {"x": 1817, "y": 2657, "rx": 118, "ry": 88},
                ],
                "land_zones": [
                    {"kind": "farm",  "centers": [[1820, 2630, 140, 95], [490, 520, 180, 135]], "max_elev": 280, "max_slope": 12},
                    {"kind": "solar", "centers": [[2520, 540, 195, 145], [375, 2000, 165, 140]], "max_elev": 285, "max_slope": 11},
                    {"kind": "eco",   "centers": [[530, 2395, 155, 140]], "max_elev": 320, "max_slope": 14},
                ],
                "land_routes": [
                    {"from": "Kovik",  "to": "Tavo",   "type": "rail"},
                    {"from": "Tavo",   "to": "Sovik",  "type": "rail"},
                    {"from": "Sovik",  "to": "Torsik", "type": "rail"},
                    {"from": "Torsik", "to": "Naren",  "type": "rail"},
                    {"from": "Sovik",  "to": "Lomik",  "type": "rail"},
                    {"from": "Lomik",  "to": "Dornak", "type": "rail"},
                    {"from": "Kovik",  "to": "Serik",  "type": "express"},
                    {"from": "Serik",  "to": "Morik",  "type": "rail"},
                    {"from": "Morik",  "to": "Dornak", "type": "rail"},
                    {"from": "Menta",  "to": "Brava",  "type": "rail"},
                    {"from": "Brava",  "to": "Rovik",  "type": "rail"},
                    {"from": "Rovik",  "to": "Miren",  "type": "rail"},
                    {"from": "Miren",  "to": "Luma",   "type": "rail"},
                    {"from": "Luma",   "to": "WestS",  "type": "rail"},
                    {"from": "Luma",   "to": "Vira",   "type": "rail"},
                    {"from": "Vira",   "to": "Norik",  "type": "rail"},
                    {"from": "Norik",  "to": "WestN",  "type": "rail"},
                    {"from": "Norik",  "to": "Kastok", "type": "express"},
                    {"from": "Kastok", "to": "Keln",   "type": "road"},
                    {"from": "Velor",  "to": "Skala",  "type": "road"},
                ],
                "water_routes": [
                    {"from": "Kovik",  "to": "Oktok",  "type": "inland"},
                    {"from": "Oktok",  "to": "Naren",  "type": "inland", "waypoints": [[1585, 1080], [1760, 640]]},
                    {"from": "Oktok",  "to": "Keln",   "type": "inland", "waypoints": [[1525, 1040], [1440, 610]]},
                    {"from": "Oktok",  "to": "Menta",  "type": "inland", "waypoints": [[1585, 1890]]},
                    {"from": "Oktok",  "to": "Velor",  "type": "inland", "waypoints": [[1510, 1750]]},
                    {"from": "Naren",  "to": "Sovik",  "type": "ocean",  "waypoints": [[2350, 210], [2860, 560]]},
                    {"from": "Sovik",  "to": "Lomik",  "type": "ocean",  "waypoints": [[2875, 1340]]},
                    {"from": "Lomik",  "to": "Dornak", "type": "ocean",  "waypoints": [[2925, 1980]]},
                    {"from": "Dornak", "to": "Brava",  "type": "ocean",  "waypoints": [[2450, 2890]]},
                    {"from": "Brava",  "to": "Rovik",  "type": "ocean",  "waypoints": [[1480, 2860]]},
                    {"from": "Keln",   "to": "Kastok", "type": "ocean",  "waypoints": [[1120, 210]]},
                ],
                "industries": [
                    {"x": 2798, "y": 2327, "cat": "space",   "tag": "发射失利停飞8年"},
                    {"x": 2666, "y": 1646, "cat": "battery", "tag": "低温电池遇瓶颈"},
                    {"x": 530,  "y": 2395, "cat": "eco",     "tag": "米尔千湖湿地保育"},
                    {"x": 1732, "y": 1528, "cat": "nuclear", "tag": "核热保底供暖"},
                ],
            },
            "local": {
                "has_dam": True,
                "has_central_lake": False,
                "zones": [
                    {"kind": "arcade",  "poly": [[1618, 1344], [1750, 1344], [1752, 1372], [1618, 1374]], "label": "极密中心黄金商办"},
                    {"kind": "arcade",  "poly": [[1616, 1280], [1646, 1280], [1646, 1348], [1616, 1348]], "label": "西黄金高密楼群"},
                    {"kind": "arcade",  "poly": [[1726, 1280], [1756, 1280], [1756, 1348], [1726, 1348]], "label": "东黄金高密楼群"},
                    {"kind": "park",    "poly": [[1646, 1300], [1726, 1300], [1726, 1348], [1646, 1348]], "label": "中央公园(交通围困)"},
                    {"kind": "grid",    "poly": [[1608, 1208], [1762, 1208], [1762, 1284], [1608, 1284]], "label": "北城老格网高密区"},
                    {"kind": "grid",    "poly": [[1614, 1392], [1754, 1392], [1748, 1482], [1612, 1480]], "label": "南岸拥堵老城区"},
                    {"kind": "port",    "poly": [[1598, 1492], [1676, 1492], [1674, 1560], [1598, 1560]], "label": "韦斯塔深水港"},
                    {"kind": "nuclear", "poly": [[1696, 1506], [1766, 1506], [1764, 1552], [1696, 1552]], "label": "科拉核热电厂"},
                    {"kind": "yard",    "poly": [[1504, 1394], [1570, 1394], [1570, 1462], [1504, 1462]], "label": "奥克托克闲置栈区"},
                ],
                "paths": [
                    {"type": "tram",    "pts": RD_CENTRAL_SPINE},
                    {"type": "road",    "pts": RD_NORTH_RING},
                    {"type": "road",    "pts": RD_CROSS_R08},
                    {"type": "road",    "pts": RD_DAM_CAUSEWAY},
                    {"type": "road",    "pts": RD_EAST_SLOPE_OLD},
                    {"type": "express", "pts": RD_SOUTH_VIADUCT},
                    {"type": "rail",    "pts": RD_EAST_RAIL},
                    {"type": "heat",    "pts": RD_HEAT_MAIN},
                    {"type": "road",    "pts": RD_KORA_BRANCH},
                ],
                "ferries": [
                    {"pts": [[1635, 1550], [1575, 1550], [1535, 1592]]},
                    {"pts": [[1614, 1346], [1555, 1295], [1518, 1215]]},
                ],
                "bridges": [
                    {"pts": [[1688, 1375], [1688, 1392]], "style": "tram", "label": "诺拉电车桥(饱和)"},
                    {"pts": [[1762, 1355], [1762, 1372]], "style": "rail", "label": "东峡铁路桥(沿用)"},
                    {"pts": [[1612, 1366], [1612, 1390]], "style": "dam",  "label": "R7 水坝(淤塞拥堵)"},
                ],
                "markers": [
                    {"x": 1686, "y": 1336, "kind": "ind",     "label": "穿心横街拥堵节点"},
                    {"x": 1685, "y": 1403, "kind": "ind",     "label": "南岸高架(遮光扰民)"},
                    {"x": 1612, "y": 1378, "kind": "ind",     "label": "R7水坝淤积痛点"},
                    {"x": 1732, "y": 1528, "kind": "nuclear", "label": "科拉核热电厂"},
                ],
            },
        },

        # =====================================================================
        # 12: 30–20年前 (高寒固态电池与极轨甲烷航天突破 + 黄金核心满载收官)
        # =====================================================================
        {
            "id": "12",
            "years": "30 — 20年前",
            "title": "固态电池与极轨航天跃升、黄金地段满载",
            "regional_plate": "23",
            "local_plate": "24",
            "use_modern": False,
            "tech_phase": "大跃升 · 固态电池/航天",
            "regional_summary": [
                "停滞被两大硬核突破打破：洛米克量产耐-40℃高寒固态电池，全境电池重卡与电动破冰渡轮成真；多尔纳克液态甲烷火箭首送气象/导航卫星入极地轨道，卡斯托克升级极轨测控主站！",
                "核热电承担基础供电，夏季光伏制甲烷储冬。丙烷仍是全境主要燃料，用于货运、矿区供热与重型破冰。",
                "内海中央-24米韦尔纳暗滩启动深海地质钻探，为未来航空枢纽选址做前期勘测（此时水面仍无岛）。"
            ],
            "local_summary": [
                "“50–20年前沿用百年规划”收官期：中轴电车大道、北环干道与东峡铁路维持百年主干骨架，中心黄金地段土地利用率达到100%满载。",
                "高寒电池公交与无人货运接管城内微循环，丙烷重车大幅撤离中心街区；旧仓储全部清出奥克托克屿（R12）。",
                "议会正式表决通过《科瓦新生总规》：锁定下一阶段拆R7水坝改桥、删R8中央公园挖中央湖建摩天轮、拆穿心横街与南岸高架、柔化R1东坡建舒适新区！"
            ],
            "regional": {
                "settlements": [
                    {"id": "Kovik",  "name": "Kovik 科维克", "tier": "capital"},
                    {"id": "Oktok",  "name": "Oktok 清退屿", "tier": "town"},
                    {"id": "Naren",  "name": "Naren 纳伦港", "tier": "city"},
                    {"id": "Keln",   "name": "Keln 凯尔恩",  "tier": "town"},
                    {"id": "Torsik", "name": "Torsik 光伏城", "tier": "city"},
                    {"id": "Sovik",  "name": "Sovik 索维克", "tier": "city"},
                    {"id": "Tavo",   "name": "Tavo 抽蓄站",  "tier": "town"},
                    {"id": "Serik",  "name": "Serik 塞里克", "tier": "town"},
                    {"id": "Lomik",  "name": "Lomik 固态电池", "tier": "city"},
                    {"id": "Morik",  "name": "Morik 锂铀矿", "tier": "town"},
                    {"id": "Dornak", "name": "Dornak 航天港", "tier": "city"},
                    {"id": "Brava",  "name": "Brava 布拉瓦", "tier": "city"},
                    {"id": "Menta",  "name": "Menta 门塔关", "tier": "town"},
                    {"id": "Rovik",  "name": "Rovik 罗维克", "tier": "town"},
                    {"id": "Miren",  "name": "Miren 米伦",   "tier": "town"},
                    {"id": "Luma",   "name": "Luma 甲烷湖",  "tier": "town"},
                    {"id": "Vira",   "name": "Vira 维拉谷",  "tier": "town"},
                    {"id": "Norik",  "name": "Norik 诺里克", "tier": "town"},
                    {"id": "Kastok", "name": "Kastok 极轨测控", "tier": "town"},
                    {"id": "Skala",  "name": "Skala 铀水电", "tier": "town"},
                    {"id": "Velor",  "name": "Velor 韦洛尔", "tier": "town"},
                ],
                "urban_zones": [
                    {"x": 1688, "y": 1385, "rx": 162, "ry": 182},
                    {"x": 2657, "y": 1023, "rx": 118, "ry": 94},
                    {"x": 2666, "y": 1646, "rx": 105, "ry": 84},
                    {"x": 1817, "y": 2657, "rx": 122, "ry": 92},
                ],
                "land_zones": [
                    {"kind": "farm",  "centers": [[1820, 2630, 140, 95], [490, 520, 180, 135]], "max_elev": 280, "max_slope": 12},
                    {"kind": "solar", "centers": [[2520, 540, 210, 155], [375, 2000, 180, 150]], "max_elev": 290, "max_slope": 12},
                    {"kind": "eco",   "centers": [[530, 2395, 175, 155], [515, 1120, 110, 320]], "max_elev": 650, "max_slope": 18},
                ],
                "land_routes": [
                    {"from": "Kovik",  "to": "Tavo",   "type": "rail"},
                    {"from": "Tavo",   "to": "Sovik",  "type": "rail"},
                    {"from": "Sovik",  "to": "Torsik", "type": "rail"},
                    {"from": "Torsik", "to": "Naren",  "type": "rail"},
                    {"from": "Sovik",  "to": "Lomik",  "type": "rail"},
                    {"from": "Lomik",  "to": "Dornak", "type": "rail"},
                    {"from": "Kovik",  "to": "Serik",  "type": "express"},
                    {"from": "Serik",  "to": "Morik",  "type": "rail"},
                    {"from": "Morik",  "to": "Dornak", "type": "rail"},
                    {"from": "Menta",  "to": "Brava",  "type": "rail"},
                    {"from": "Brava",  "to": "Rovik",  "type": "rail"},
                    {"from": "Rovik",  "to": "Miren",  "type": "rail"},
                    {"from": "Miren",  "to": "Luma",   "type": "rail"},
                    {"from": "Luma",   "to": "WestS",  "type": "rail"},
                    {"from": "Luma",   "to": "Vira",   "type": "rail"},
                    {"from": "Vira",   "to": "Norik",  "type": "rail"},
                    {"from": "Norik",  "to": "WestN",  "type": "rail"},
                    {"from": "Norik",  "to": "Kastok", "type": "express"},
                    {"from": "Kastok", "to": "Keln",   "type": "express"},
                    {"from": "Velor",  "to": "Skala",  "type": "road"},
                ],
                "water_routes": [
                    {"from": "Kovik",  "to": "Oktok",  "type": "inland"},
                    {"from": "Oktok",  "to": "Naren",  "type": "inland", "waypoints": [[1585, 1080], [1760, 640]]},
                    {"from": "Oktok",  "to": "Keln",   "type": "inland", "waypoints": [[1525, 1040], [1440, 610]]},
                    {"from": "Oktok",  "to": "Menta",  "type": "inland", "waypoints": [[1585, 1890]]},
                    {"from": "Oktok",  "to": "Velor",  "type": "inland", "waypoints": [[1510, 1750]]},
                    {"from": "Naren",  "to": "Sovik",  "type": "ocean",  "waypoints": [[2350, 210], [2860, 560]]},
                    {"from": "Sovik",  "to": "Lomik",  "type": "ocean",  "waypoints": [[2875, 1340]]},
                    {"from": "Lomik",  "to": "Dornak", "type": "ocean",  "waypoints": [[2925, 1980]]},
                    {"from": "Dornak", "to": "Brava",  "type": "ocean",  "waypoints": [[2450, 2890]]},
                    {"from": "Brava",  "to": "Rovik",  "type": "ocean",  "waypoints": [[1480, 2860]]},
                    {"from": "Keln",   "to": "Kastok", "type": "ocean",  "waypoints": [[1120, 210]]},
                ],
                "industries": [
                    {"x": 2798, "y": 2327, "cat": "space",   "tag": "极轨甲烷火箭首飞"},
                    {"x": 874,  "y": 292,  "cat": "space",   "tag": "卡斯托克极轨测控"},
                    {"x": 2666, "y": 1646, "cat": "battery", "tag": "高寒固态电池量产"},
                    {"x": 1599, "y": 1923, "cat": "transit", "tag": "暗滩地质勘测(未填海)"},
                    {"x": 2518, "y": 558,  "cat": "solar",   "tag": "夏阳光伏甲烷储备"},
                ],
            },
            "local": {
                "has_dam": True,
                "has_central_lake": False,
                "zones": [
                    {"kind": "arcade",  "poly": [[1618, 1344], [1750, 1344], [1752, 1372], [1618, 1374]], "label": "满载黄金中心核心"},
                    {"kind": "arcade",  "poly": [[1616, 1280], [1646, 1280], [1646, 1348], [1616, 1348]], "label": "黄金西商务区"},
                    {"kind": "arcade",  "poly": [[1726, 1280], [1756, 1280], [1756, 1348], [1726, 1348]], "label": "黄金东金融区"},
                    {"kind": "park",    "poly": [[1646, 1300], [1726, 1300], [1726, 1348], [1646, 1348]], "label": "中央公园(拟改湖)"},
                    {"kind": "grid",    "poly": [[1608, 1208], [1762, 1208], [1762, 1284], [1608, 1284]], "label": "北城百年格网"},
                    {"kind": "grid",    "poly": [[1614, 1392], [1754, 1392], [1748, 1482], [1612, 1480]], "label": "南岸综合区"},
                    {"kind": "port",    "poly": [[1598, 1492], [1676, 1492], [1674, 1560], [1598, 1560]], "label": "韦斯塔电池货运港"},
                    {"kind": "nuclear", "poly": [[1696, 1506], [1766, 1506], [1764, 1552], [1696, 1552]], "label": "科拉核热电总站"},
                    {"kind": "park",    "poly": [[1504, 1394], [1570, 1394], [1570, 1462], [1504, 1462]], "label": "奥克托克腾退待建"},
                ],
                "paths": [
                    {"type": "tram",    "pts": RD_CENTRAL_SPINE},
                    {"type": "road",    "pts": RD_NORTH_RING},
                    {"type": "road",    "pts": RD_CROSS_R08},
                    {"type": "road",    "pts": RD_DAM_CAUSEWAY},
                    {"type": "road",    "pts": RD_EAST_SLOPE_OLD},
                    {"type": "express", "pts": RD_SOUTH_VIADUCT},
                    {"type": "rail",    "pts": RD_EAST_RAIL},
                    {"type": "heat",    "pts": RD_HEAT_MAIN},
                    {"type": "road",    "pts": RD_KORA_BRANCH},
                ],
                "ferries": [
                    {"pts": [[1635, 1550], [1575, 1550], [1535, 1592]]},
                    {"pts": [[1614, 1346], [1555, 1295], [1518, 1215]]},
                ],
                "bridges": [
                    {"pts": [[1688, 1375], [1688, 1392]], "style": "tram", "label": "诺拉电车桥(沿用)"},
                    {"pts": [[1762, 1355], [1762, 1372]], "style": "rail", "label": "东峡铁路桥(沿用)"},
                    {"pts": [[1612, 1366], [1612, 1390]], "style": "dam",  "label": "R7 水坝(定案拆除)"},
                ],
                "markers": [
                    {"x": 1688, "y": 1356, "kind": "civic",   "label": "满载黄金中心"},
                    {"x": 1686, "y": 1326, "kind": "park",    "label": "中央公园(下期挖湖)"},
                    {"x": 1636, "y": 1532, "kind": "battery", "label": "电动渡轮港"},
                    {"x": 1732, "y": 1528, "kind": "nuclear", "label": "科拉核热电厂"},
                ],
            },
        },

        # =====================================================================
        # 13: 20–10年前 (拆R7坝改桥 + R8删公园挖中央湖建摩天轮 + 拆老路 + 保历史 + R1柔化东坡新区 + R12度假岛)
        # =====================================================================
        {
            "id": "13",
            "years": "20 — 10年前",
            "title": "拆坝改桥、挖中央湖、保老城与柔坡新区",
            "regional_plate": "25",
            "local_plate": "26",
            "use_modern": False,
            "tech_phase": "宜居更新 · 生态景观",
            "regional_summary": [
                "全境迈入生态与品质并重阶段：西部维拉细河（R13）、斯卡拉峡河（R14）与米尔千湖湿地（R15）划为永久水源与湿地生态保育带。",
                "保留东峰塔罗（R3）与东南莫伦雪山（R5）自然风貌；高寒电网把核热、水电、托尔西克/卢马夏阳光伏—甲烷与洛米克电池储能连成一体。",
                "此时仍未建成机场岛（用base底图），-24米韦尔纳暗滩围堰勘察就绪，跨区域航空仍靠陆上短距起降坪与海铁联运。"
            ],
            "local_summary": [
                "【拆旧】拆除R7河口水坝改建跨河大桥；删掉R8中央公园并拆除穿心横街、水坝堤道与南岸高架货运快道！",
                "【造景与沿用】在R8挖出平缓岸坡的诺拉中央湖，湖畔陆地建起标志性摩天轮；沿用百年中轴电车大道（顺湖东绕行）、北环干道与东峡铁路。",
                "【保旧与建新】完整保留诺拉—索拉河弯历史石街与千年石拱桥；柔化R1东北坡建整齐舒适东坡新区；R12奥克托克岛添大桥高速立交出口、环岛公路、海滩、码头、度假屋与酒店！"
            ],
            "regional": {
                "settlements": [
                    {"id": "Kovik",  "name": "Kovik 科维克", "tier": "capital"},
                    {"id": "Oktok",  "name": "Oktok 度假岛", "tier": "town"},
                    {"id": "Naren",  "name": "Naren 纳伦港", "tier": "city"},
                    {"id": "Keln",   "name": "Keln 凯尔恩",  "tier": "town"},
                    {"id": "Torsik", "name": "Torsik 光伏城", "tier": "city"},
                    {"id": "Sovik",  "name": "Sovik 索维克", "tier": "city"},
                    {"id": "Tavo",   "name": "Tavo 抽蓄站",  "tier": "town"},
                    {"id": "Serik",  "name": "Serik 塞里克", "tier": "town"},
                    {"id": "Lomik",  "name": "Lomik 电池港", "tier": "city"},
                    {"id": "Morik",  "name": "Morik 清洁矿", "tier": "town"},
                    {"id": "Dornak", "name": "Dornak 航天港", "tier": "city"},
                    {"id": "Brava",  "name": "Brava 布拉瓦", "tier": "city"},
                    {"id": "Menta",  "name": "Menta 门塔关", "tier": "town"},
                    {"id": "Rovik",  "name": "Rovik 罗维克", "tier": "town"},
                    {"id": "Miren",  "name": "Miren 湿地镇", "tier": "town"},
                    {"id": "Luma",   "name": "Luma 双湖城",  "tier": "town"},
                    {"id": "Vira",   "name": "Vira 生态谷",  "tier": "town"},
                    {"id": "Norik",  "name": "Norik 诺里克", "tier": "town"},
                    {"id": "Kastok", "name": "Kastok 极轨测控", "tier": "town"},
                    {"id": "Skala",  "name": "Skala 峡水电", "tier": "town"},
                    {"id": "Velor",  "name": "Velor 韦洛尔", "tier": "town"},
                ],
                "urban_zones": [
                    {"x": 1698, "y": 1372, "rx": 175, "ry": 185},
                    {"x": 2657, "y": 1023, "rx": 118, "ry": 94},
                    {"x": 2666, "y": 1646, "rx": 108, "ry": 86},
                    {"x": 1817, "y": 2657, "rx": 124, "ry": 92},
                ],
                "land_zones": [
                    {"kind": "farm",  "centers": [[1820, 2630, 140, 95], [490, 520, 175, 130]], "max_elev": 280, "max_slope": 12},
                    {"kind": "solar", "centers": [[2520, 540, 215, 160], [375, 2000, 185, 155]], "max_elev": 290, "max_slope": 12},
                    {"kind": "eco",   "centers": [[530, 2395, 195, 170], [515, 1120, 125, 360], [1080, 1825, 145, 120], [2000, 1160, 145, 140]], "max_elev": 1500, "max_slope": 30},
                ],
                "land_routes": [
                    {"from": "Kovik",  "to": "Tavo",   "type": "rail"},
                    {"from": "Tavo",   "to": "Sovik",  "type": "rail"},
                    {"from": "Sovik",  "to": "Torsik", "type": "rail"},
                    {"from": "Torsik", "to": "Naren",  "type": "rail"},
                    {"from": "Sovik",  "to": "Lomik",  "type": "rail"},
                    {"from": "Lomik",  "to": "Dornak", "type": "rail"},
                    {"from": "Kovik",  "to": "Serik",  "type": "express"},
                    {"from": "Serik",  "to": "Morik",  "type": "rail"},
                    {"from": "Morik",  "to": "Dornak", "type": "rail"},
                    {"from": "Menta",  "to": "Brava",  "type": "rail"},
                    {"from": "Brava",  "to": "Rovik",  "type": "rail"},
                    {"from": "Rovik",  "to": "Miren",  "type": "rail"},
                    {"from": "Miren",  "to": "Luma",   "type": "rail"},
                    {"from": "Luma",   "to": "WestS",  "type": "rail"},
                    {"from": "Luma",   "to": "Vira",   "type": "rail"},
                    {"from": "Vira",   "to": "Norik",  "type": "rail"},
                    {"from": "Norik",  "to": "WestN",  "type": "rail"},
                    {"from": "Norik",  "to": "Kastok", "type": "express"},
                    {"from": "Kastok", "to": "Keln",   "type": "express"},
                    {"from": "Velor",  "to": "Skala",  "type": "road"},
                ],
                "water_routes": [
                    {"from": "Kovik",  "to": "Oktok",  "type": "inland"},
                    {"from": "Oktok",  "to": "Naren",  "type": "inland", "waypoints": [[1585, 1080], [1760, 640]]},
                    {"from": "Oktok",  "to": "Keln",   "type": "inland", "waypoints": [[1525, 1040], [1440, 610]]},
                    {"from": "Oktok",  "to": "Menta",  "type": "inland", "waypoints": [[1585, 1890]]},
                    {"from": "Oktok",  "to": "Velor",  "type": "inland", "waypoints": [[1510, 1750]]},
                    {"from": "Naren",  "to": "Sovik",  "type": "ocean",  "waypoints": [[2350, 210], [2860, 560]]},
                    {"from": "Sovik",  "to": "Lomik",  "type": "ocean",  "waypoints": [[2875, 1340]]},
                    {"from": "Lomik",  "to": "Dornak", "type": "ocean",  "waypoints": [[2925, 1980]]},
                    {"from": "Dornak", "to": "Brava",  "type": "ocean",  "waypoints": [[2450, 2890]]},
                    {"from": "Brava",  "to": "Rovik",  "type": "ocean",  "waypoints": [[1480, 2860]]},
                    {"from": "Keln",   "to": "Kastok", "type": "ocean",  "waypoints": [[1120, 210]]},
                ],
                "industries": [
                    {"x": 2798, "y": 2327, "cat": "space",   "tag": "极轨甲烷航天港"},
                    {"x": 2518, "y": 558,  "cat": "solar",   "tag": "夏阳光伏合成甲烷"},
                    {"x": 373,  "y": 1997, "cat": "solar",   "tag": "卢马光伏甲烷库"},
                    {"x": 2666, "y": 1646, "cat": "battery", "tag": "高寒固态电池中心"},
                    {"x": 530,  "y": 2395, "cat": "eco",     "tag": "米尔千湖湿地公园"},
                    {"x": 1599, "y": 1923, "cat": "transit", "tag": "暗滩围堰勘测(未成岛)"},
                ],
            },
            "local": {
                "has_dam": False,
                "has_central_lake": True,
                "central_lake_poly": CENTRAL_LAKE_POLY,
                "central_lake_channel": CENTRAL_LAKE_CHANNEL,
                "ferris_wheel": {"x": 1656.5853, "y": 1368.0182, "label": "诺拉摩天轮(湖畔陆地)"},
                "zones": [
                    {"kind": "heritage", "poly": [[1654, 1364], [1728, 1364], [1726, 1418], [1654, 1418]], "label": "保留河弯历史街区"},
                    {"kind": "park",     "poly": [[1630, 1292], [1740, 1292], [1740, 1368], [1630, 1368]], "label": ""},
                    {"kind": "newtown",  "poly": [[1754, 1226], [1802, 1226], [1798, 1354], [1754, 1354]], "label": "东坡柔化舒适新区(R1)"},
                    {"kind": "newtown",  "poly": [[1614, 1208], [1748, 1208], [1748, 1288], [1614, 1288]], "label": "北城整齐舒居新区"},
                    {"kind": "arcade",   "poly": [[1620, 1420], [1746, 1420], [1742, 1482], [1618, 1480]], "label": "南岸宜居商住区"},
                    {"kind": "port",     "poly": [[1598, 1492], [1676, 1492], [1674, 1560], [1598, 1560]], "label": "韦斯塔洁净港"},
                    {"kind": "nuclear",  "poly": [[1696, 1506], [1766, 1506], [1764, 1552], [1696, 1552]], "label": "科拉清洁核热站"},
                    {"kind": "resort",   "poly": [[1498, 1384], [1574, 1384], [1574, 1470], [1498, 1470]], "label": "奥克托克度假岛(R12)"},
                ],
                "paths": [
                    # Retained century-old arterials (沿用!)
                    {"type": "tram",      "pts": RD_CENTRAL_SPINE_LAKE},
                    {"type": "road",      "pts": RD_NORTH_RING},
                    {"type": "rail",      "pts": RD_EAST_RAIL},
                    {"type": "heat",      "pts": RD_HEAT_LAKE},
                    # New neat roads & Oktok R12 ring + bridge interchange exit!
                    {"type": "road",      "pts": RD_NEW_EAST_SLOPE},
                    {"type": "express",   "pts": RD_MOUTH_BRIDGE_APPROACH},
                    {"type": "express",   "pts": RD_OKTOK_INTERCHANGE_RAMP},
                    {"type": "express",   "pts": RD_OKTOK_LOOP_RAMP},
                    {"type": "ring",      "pts": RD_OKTOK_RING},
                    {"type": "road",      "pts": RD_KORA_BRANCH},
                    # Explicitly shown DEMOLISHED legacy roads (已拆除!)
                    {"type": "demolished", "pts": RD_CROSS_R08},
                    {"type": "demolished", "pts": RD_SOUTH_VIADUCT},
                ],
                "ferries": [
                    {"pts": [[1635, 1550], [1575, 1550], [1535, 1592]]},
                    {"pts": [[1542, 1456], [1518, 1495], [1485, 1545]]},
                ],
                "bridges": [
                    {"pts": [[1706, 1374], [1706, 1394]], "style": "tram", "label": "湖东电车桥"},
                    {"pts": [[1688, 1375], [1688, 1392]], "style": "ped",     "label": "诺拉千年石桥(步行保育)"},
                    {"pts": [[1762, 1355], [1762, 1372]], "style": "rail",    "label": "东峡铁路桥(沿用)"},
                    {"pts": [[1612, 1362], [1612, 1394]], "style": "express", "label": "R7 科瓦河口大桥(拆坝改建)"},
                ],
                "markers": [
                    {"x": 1688, "y": 1326, "kind": "lake",   "label": "R8 诺拉中央湖(删公园挖湖)"},
                    {"x": 1574, "y": 1416, "kind": "interchange", "label": "R12 大桥高速立交出入口"},
                    {"x": 1538, "y": 1442, "kind": "beach",  "label": "马蹄湾公共海滩与码头"},
                    {"x": 1514, "y": 1422, "kind": "resort", "label": "西岬度假屋与海景酒店"},
                    {"x": 1774, "y": 1286, "kind": "park",   "label": "R1 东坡柔化新区"},
                    {"x": 1690, "y": 1404, "kind": "demol",  "label": "已拆:南岸高架/穿心横街"},
                ],
            },
        },

        # =====================================================================
        # 14: 10年前–现在 (ONLY period using modern terrain! 填海建成艾诺瓦机场岛!)
        # =====================================================================
        {
            "id": "14",
            "years": "10年前 — 现在",
            "title": "艾诺瓦填海机场岛与极地宜居都会",
            "regional_plate": "27",
            "local_plate": "28",
            "use_modern": True,
            "tech_phase": "现代均衡 · 填海空港/航天",
            "regional_summary": [
                "近十年重大工程：在内海中央-24米暗滩正式填海建成3.6×1.1公里艾诺瓦机场岛（Aernova，本图首次启用modern底图），以核余热融雪双跑道与跨海隧桥直连科维克。",
                "无油文明臻于成熟：核热电、夏阳光伏合成甲烷、高寒固态电池与丙烷燃料供应四网协同，多尔纳克常态化发射极轨甲烷火箭（但仍面临冻土维护高成本与极光磁暴干扰）。",
                "西部维拉细河（R13）、斯卡拉峡河（R14）、米尔千湖湿地（R15）与卢马双湖（R16）实现生态保育、水电与绿色廊道共存。"
            ],
            "local_summary": [
                "科维克呈现最终宜居蓝图：R7 河口大桥车流顺畅、潮水重归河弯；R8 诺拉中央湖碧波荡漾、湖岸平缓、湖畔陆地摩天轮成为极北天际地标。",
                "道路脉络清晰：永久沿用百年前中轴电车大道、北环干道与东峡铁路；已彻底拆除穿心横街、R7老水坝堤道与南岸高架货运快道。",
                "保留诺拉—索拉河弯历史街区；R1柔化东坡与北城整齐舒适新区满员宜居；R12奥克托克度假岛凭立交出口、环岛路、公共海滩、码头、度假屋与酒店火爆全境，南端跨海隧桥直奔艾诺瓦机场岛！"
            ],
            "regional": {
                "settlements": [
                    {"id": "Kovik",   "name": "Kovik 科维克",   "tier": "capital"},
                    {"id": "Aernova", "name": "Aernova 机场岛", "tier": "city"},
                    {"id": "Oktok",   "name": "Oktok 度假岛",   "tier": "town"},
                    {"id": "Naren",   "name": "Naren 纳伦港",   "tier": "city"},
                    {"id": "Keln",    "name": "Keln 凯尔恩",    "tier": "town"},
                    {"id": "Torsik",  "name": "Torsik 光伏城",  "tier": "city"},
                    {"id": "Sovik",   "name": "Sovik 索维克",   "tier": "city"},
                    {"id": "Tavo",    "name": "Tavo 抽蓄站",    "tier": "town"},
                    {"id": "Serik",   "name": "Serik 塞里克",   "tier": "town"},
                    {"id": "Lomik",   "name": "Lomik 固态电池", "tier": "city"},
                    {"id": "Morik",   "name": "Morik 清洁矿",   "tier": "town"},
                    {"id": "Dornak",  "name": "Dornak 航天港",  "tier": "city"},
                    {"id": "Brava",   "name": "Brava 布拉瓦",   "tier": "city"},
                    {"id": "Menta",   "name": "Menta 门塔关",   "tier": "town"},
                    {"id": "Rovik",   "name": "Rovik 罗维克",   "tier": "town"},
                    {"id": "Miren",   "name": "Miren 湿地镇",   "tier": "town"},
                    {"id": "Luma",    "name": "Luma 双湖城",    "tier": "town"},
                    {"id": "Vira",    "name": "Vira 生态谷",    "tier": "town"},
                    {"id": "Norik",   "name": "Norik 诺里克",   "tier": "town"},
                    {"id": "Kastok",  "name": "Kastok 极轨测控","tier": "town"},
                    {"id": "Skala",   "name": "Skala 峡水电",   "tier": "town"},
                    {"id": "Velor",   "name": "Velor 韦洛尔",   "tier": "town"},
                ],
                "urban_zones": [
                    {"x": 1698, "y": 1372, "rx": 180, "ry": 188},
                    {"x": 2657, "y": 1023, "rx": 120, "ry": 96},
                    {"x": 2666, "y": 1646, "rx": 110, "ry": 88},
                    {"x": 1817, "y": 2657, "rx": 126, "ry": 94},
                ],
                "land_zones": [
                    {"kind": "farm",  "centers": [[1820, 2630, 140, 95], [490, 520, 175, 130]], "max_elev": 280, "max_slope": 12},
                    {"kind": "solar", "centers": [[2520, 540, 220, 165], [375, 2000, 190, 160]], "max_elev": 290, "max_slope": 12},
                    {"kind": "eco",   "centers": [[530, 2395, 200, 175], [515, 1120, 125, 360], [1080, 1825, 145, 120], [2000, 1160, 145, 140]], "max_elev": 1500, "max_slope": 30},
                ],
                "land_routes": [
                    {"from": "Kovik",  "to": "Tavo",   "type": "rail"},
                    {"from": "Tavo",   "to": "Sovik",  "type": "rail"},
                    {"from": "Sovik",  "to": "Torsik", "type": "rail"},
                    {"from": "Torsik", "to": "Naren",  "type": "rail"},
                    {"from": "Sovik",  "to": "Lomik",  "type": "rail"},
                    {"from": "Lomik",  "to": "Dornak", "type": "rail"},
                    {"from": "Kovik",  "to": "Serik",  "type": "express"},
                    {"from": "Serik",  "to": "Morik",  "type": "rail"},
                    {"from": "Morik",  "to": "Dornak", "type": "rail"},
                    {"from": "Menta",  "to": "Brava",  "type": "rail"},
                    {"from": "Brava",  "to": "Rovik",  "type": "rail"},
                    {"from": "Rovik",  "to": "Miren",  "type": "rail"},
                    {"from": "Miren",  "to": "Luma",   "type": "rail"},
                    {"from": "Luma",   "to": "WestS",  "type": "rail"},
                    {"from": "Luma",   "to": "Vira",   "type": "rail"},
                    {"from": "Vira",   "to": "Norik",  "type": "rail"},
                    {"from": "Norik",  "to": "WestN",  "type": "rail"},
                    {"from": "Norik",  "to": "Kastok", "type": "express"},
                    {"from": "Kastok", "to": "Keln",   "type": "express"},
                    {"from": "Velor",  "to": "Skala",  "type": "road"},
                ],
                "bridges": [
                    {"from": "Kovik",   "to": "Aernova", "start_xy": [1636, 1532], "waypoints": [[1618, 1715]], "label": "艾诺瓦跨海隧桥(近10年)"},
                    {"from": "Aernova", "to": "Menta",   "waypoints": [[1618, 2115]], "label": "南岸空港联接线"},
                ],
                "water_routes": [
                    {"from": "Kovik",  "to": "Oktok",  "type": "inland"},
                    {"from": "Oktok",  "to": "Naren",  "type": "inland", "waypoints": [[1585, 1080], [1760, 640]]},
                    {"from": "Oktok",  "to": "Keln",   "type": "inland", "waypoints": [[1525, 1040], [1440, 610]]},
                    {"from": "Oktok",  "to": "Velor",  "type": "inland", "waypoints": [[1495, 1785]]},
                    {"from": "Naren",  "to": "Sovik",  "type": "ocean",  "waypoints": [[2350, 210], [2860, 560]]},
                    {"from": "Sovik",  "to": "Lomik",  "type": "ocean",  "waypoints": [[2875, 1340]]},
                    {"from": "Lomik",  "to": "Dornak", "type": "ocean",  "waypoints": [[2925, 1980]]},
                    {"from": "Dornak", "to": "Brava",  "type": "ocean",  "waypoints": [[2450, 2890]]},
                    {"from": "Brava",  "to": "Rovik",  "type": "ocean",  "waypoints": [[1480, 2860]]},
                    {"from": "Keln",   "to": "Kastok", "type": "ocean",  "waypoints": [[1120, 210]]},
                ],
                "industries": [
                    {"x": 1599, "y": 1923, "cat": "airport", "tag": "艾诺瓦填海融雪空港"},
                    {"x": 2798, "y": 2327, "cat": "space",   "tag": "常态化极轨甲烷航天"},
                    {"x": 874,  "y": 292,  "cat": "space",   "tag": "极轨卫星测控站"},
                    {"x": 2518, "y": 558,  "cat": "solar",   "tag": "夏阳光伏合成甲烷阵"},
                    {"x": 373,  "y": 1997, "cat": "solar",   "tag": "卢马双湖储能库"},
                    {"x": 2666, "y": 1646, "cat": "battery", "tag": "高寒固态电池港"},
                    {"x": 530,  "y": 2395, "cat": "eco",     "tag": "米尔千湖生态保育"},
                ],
            },
            "local": {
                "has_dam": False,
                "has_central_lake": True,
                "central_lake_poly": CENTRAL_LAKE_POLY,
                "central_lake_channel": CENTRAL_LAKE_CHANNEL,
                "ferris_wheel": {"x": 1656.5853, "y": 1368.0182, "label": "诺拉摩天轮(湖畔陆地)"},
                "zones": [
                    {"kind": "heritage", "poly": [[1654, 1364], [1728, 1364], [1726, 1418], [1654, 1418]], "label": "诺拉-索拉历史街区"},
                    {"kind": "park",     "poly": [[1630, 1292], [1740, 1292], [1740, 1368], [1630, 1368]], "label": ""},
                    {"kind": "newtown",  "poly": [[1754, 1226], [1802, 1226], [1798, 1354], [1754, 1354]], "label": "东坡舒适新区(R1)"},
                    {"kind": "newtown",  "poly": [[1614, 1208], [1748, 1208], [1748, 1288], [1614, 1288]], "label": "北城整齐舒适新区"},
                    {"kind": "arcade",   "poly": [[1620, 1420], [1746, 1420], [1742, 1482], [1618, 1480]], "label": "南岸宜居商住区"},
                    {"kind": "port",     "poly": [[1598, 1492], [1676, 1492], [1674, 1560], [1598, 1560]], "label": "韦斯塔空铁联运港"},
                    {"kind": "nuclear",  "poly": [[1696, 1506], [1766, 1506], [1764, 1552], [1696, 1552]], "label": "科拉清洁核热站"},
                    {"kind": "resort",   "poly": [[1498, 1384], [1574, 1384], [1574, 1470], [1498, 1470]], "label": "奥克托克度假岛(R12)"},
                ],
                "paths": [
                    # Retained century-old trunk roads
                    {"type": "tram",       "pts": RD_CENTRAL_SPINE_LAKE},
                    {"type": "road",       "pts": RD_NORTH_RING},
                    {"type": "rail",       "pts": RD_EAST_RAIL},
                    {"type": "heat",       "pts": RD_HEAT_LAKE},
                    # New districts + R07 Bridge + R12 Oktok Interchange & Ring Road
                    {"type": "road",       "pts": RD_NEW_EAST_SLOPE},
                    {"type": "express",    "pts": RD_MOUTH_BRIDGE_APPROACH},
                    {"type": "express",    "pts": RD_OKTOK_INTERCHANGE_RAMP},
                    {"type": "express",    "pts": RD_OKTOK_LOOP_RAMP},
                    {"type": "ring",       "pts": RD_OKTOK_RING},
                    {"type": "road",       "pts": RD_KORA_BRANCH},
                    # Period 14 Airport Sea-Crossing Bridge-Tunnel!
                    {"type": "airport",    "pts": [[1636, 1532], [1632, 1566], [1626, 1598]]},
                ],
                "ferries": [
                    {"pts": [[1542, 1456], [1518, 1495], [1485, 1545]]},
                    {"pts": [[1608, 1545], [1545, 1560], [1495, 1585]]},
                ],
                "bridges": [
                    {"pts": [[1706, 1374], [1706, 1394]], "style": "tram", "label": "湖东电车桥"},
                    {"pts": [[1688, 1375], [1688, 1392]], "style": "ped",     "label": "诺拉千年石桥(步行)"},
                    {"pts": [[1762, 1355], [1762, 1372]], "style": "rail",    "label": "东峡铁路桥(沿用)"},
                    {"pts": [[1612, 1362], [1612, 1394]], "style": "express", "label": "R7 科瓦河口大桥(原坝址)"},
                ],
                "markers": [
                    {"x": 1688, "y": 1326, "kind": "lake",        "label": "R8 诺拉中央湖(平缓绿坡)"},
                    {"x": 1574, "y": 1416, "kind": "interchange", "label": "R12 岛上立交出入口"},
                    {"x": 1538, "y": 1442, "kind": "beach",       "label": "公共海滩与游艇码头"},
                    {"x": 1514, "y": 1422, "kind": "resort",      "label": "度假屋与海景酒店"},
                    {"x": 1774, "y": 1286, "kind": "park",        "label": "R1 东坡舒适新区"},
                    {"x": 1626, "y": 1584, "kind": "airport",     "label": "↓艾诺瓦机场跨海隧桥"},
                ],
            },
        },
    ]

    plan = {
        "meta": meta,
        "places": places,
        "geo_labels": geo_labels,
        "studio_hydro": studio_hydro,
        "periods": periods,
    }
    OUT_PATH.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Wrote {OUT_PATH} ({len(periods)} periods, {len(places)} places)")


if __name__ == "__main__":
    build_plan()
