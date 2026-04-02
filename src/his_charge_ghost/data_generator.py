"""
HIS收费数据生成器
生成模拟HIS收费数据，包含正常收费和幽灵对冲模式
"""

import csv
import json
import random
import argparse
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Dict, Any, Optional


# 科室配置
DEPARTMENTS = [
    {"id": "D001", "name": "心内科", "category": "内科"},
    {"id": "D002", "name": "呼吸内科", "category": "内科"},
    {"id": "D003", "name": "消化内科", "category": "内科"},
    {"id": "D004", "name": "神经内科", "category": "内科"},
    {"id": "D005", "name": "内分泌科", "category": "内科"},
    {"id": "D006", "name": "骨科", "category": "外科"},
    {"id": "D007", "name": "普外科", "category": "外科"},
    {"id": "D008", "name": "泌尿外科", "category": "外科"},
    {"id": "D009", "name": "神经外科", "category": "外科"},
    {"id": "D010", "name": "妇产科", "category": "外科"},
    {"id": "D011", "name": "儿科", "category": "其他"},
    {"id": "D012", "name": "眼科", "category": "其他"},
    {"id": "D013", "name": "耳鼻喉科", "category": "其他"},
    {"id": "D014", "name": "口腔科", "category": "其他"},
    {"id": "D015", "name": "皮肤科", "category": "其他"},
    {"id": "D016", "name": "中医科", "category": "其他"},
    {"id": "D017", "name": "康复科", "category": "其他"},
    {"id": "D018", "name": "麻醉科", "category": "其他"},
    {"id": "D019", "name": "检验科", "category": "医技"},
    {"id": "D020", "name": "放射科", "category": "医技"},
    {"id": "D021", "name": "超声科", "category": "医技"},
    {"id": "D022", "name": "心电图室", "category": "医技"},
    {"id": "D023", "name": "内镜中心", "category": "医技"},
    {"id": "D024", "name": "药剂科", "category": "其他"},
    {"id": "D025", "name": "体检科", "category": "其他"},
]

# 收费项目配置（科室-收费项映射）
CHARGE_ITEMS = {
    "D001": [  # 心内科
        {"id": "C001", "name": "心电图检查", "price_range": (30, 80), "unit": "次"},
        {"id": "C002", "name": "动态心电图", "price_range": (150, 300), "unit": "次"},
        {"id": "C003", "name": "心脏彩超", "price_range": (120, 250), "unit": "次"},
        {"id": "C004", "name": "心肌酶谱检测", "price_range": (80, 150), "unit": "项"},
        {"id": "C005", "name": "冠状动脉CTA", "price_range": (500, 1200), "unit": "次"},
    ],
    "D002": [  # 呼吸内科
        {"id": "C006", "name": "胸片", "price_range": (50, 100), "unit": "次"},
        {"id": "C007", "name": "胸部CT", "price_range": (200, 500), "unit": "次"},
        {"id": "C008", "name": "肺功能检查", "price_range": (100, 200), "unit": "次"},
        {"id": "C009", "name": "血气分析", "price_range": (40, 80), "unit": "项"},
        {"id": "C010", "name": "支气管镜检查", "price_range": (300, 600), "unit": "次"},
    ],
    "D003": [  # 消化内科
        {"id": "C011", "name": "胃镜检查", "price_range": (200, 400), "unit": "次"},
        {"id": "C012", "name": "肠镜检查", "price_range": (300, 600), "unit": "次"},
        {"id": "C013", "name": "腹部彩超", "price_range": (80, 150), "unit": "次"},
        {"id": "C014", "name": "肝功能检测", "price_range": (50, 120), "unit": "项"},
        {"id": "C015", "name": "碳13呼气试验", "price_range": (100, 200), "unit": "次"},
    ],
    "D004": [  # 神经内科
        {"id": "C016", "name": "头颅CT", "price_range": (150, 350), "unit": "次"},
        {"id": "C017", "name": "头颅MRI", "price_range": (400, 800), "unit": "次"},
        {"id": "C018", "name": "脑电图检查", "price_range": (100, 200), "unit": "次"},
        {"id": "C019", "name": "经颅多普勒", "price_range": (80, 150), "unit": "次"},
    ],
    "D005": [  # 内分泌科
        {"id": "C020", "name": "血糖检测", "price_range": (10, 30), "unit": "项"},
        {"id": "C021", "name": "糖化血红蛋白", "price_range": (40, 80), "unit": "项"},
        {"id": "C022", "name": "甲状腺功能检测", "price_range": (100, 200), "unit": "项"},
        {"id": "C023", "name": "性激素检测", "price_range": (150, 300), "unit": "项"},
    ],
    "D006": [  # 骨科
        {"id": "C024", "name": "X线检查", "price_range": (50, 100), "unit": "次"},
        {"id": "C025", "name": "CT检查", "price_range": (200, 500), "unit": "次"},
        {"id": "C026", "name": "MRI检查", "price_range": (400, 800), "unit": "次"},
        {"id": "C027", "name": "骨密度检测", "price_range": (80, 150), "unit": "次"},
        {"id": "C028", "name": "关节腔注射", "price_range": (50, 150), "unit": "次"},
    ],
    "D007": [  # 普外科
        {"id": "C029", "name": "腹部CT", "price_range": (200, 500), "unit": "次"},
        {"id": "C030", "name": "腹部MRI", "price_range": (400, 800), "unit": "次"},
        {"id": "C031", "name": "浅表器官彩超", "price_range": (60, 120), "unit": "次"},
        {"id": "C032", "name": "换药费", "price_range": (10, 30), "unit": "次"},
    ],
    "D008": [  # 泌尿外科
        {"id": "C033", "name": "泌尿系彩超", "price_range": (80, 150), "unit": "次"},
        {"id": "C034", "name": "膀胱镜检查", "price_range": (150, 300), "unit": "次"},
        {"id": "C035", "name": "前列腺特异抗原", "price_range": (80, 150), "unit": "项"},
    ],
    "D009": [  # 神经外科
        {"id": "C036", "name": "头颅CT", "price_range": (150, 350), "unit": "次"},
        {"id": "C037", "name": "头颅MRI", "price_range": (400, 800), "unit": "次"},
        {"id": "C038", "name": "脑血管造影", "price_range": (800, 1500), "unit": "次"},
    ],
    "D010": [  # 妇产科
        {"id": "C039", "name": "妇科彩超", "price_range": (80, 150), "unit": "次"},
        {"id": "C040", "name": "阴道镜检查", "price_range": (100, 200), "unit": "次"},
        {"id": "C041", "name": "产科彩超", "price_range": (100, 200), "unit": "次"},
        {"id": "C042", "name": "胎心监护", "price_range": (30, 60), "unit": "次"},
    ],
    "D011": [  # 儿科
        {"id": "C043", "name": "儿科检查", "price_range": (20, 50), "unit": "次"},
        {"id": "C044", "name": "雾化治疗", "price_range": (20, 50), "unit": "次"},
        {"id": "C045", "name": "静脉输液", "price_range": (10, 30), "unit": "次"},
    ],
    "D012": [  # 眼科
        {"id": "C046", "name": "视力检查", "price_range": (10, 30), "unit": "次"},
        {"id": "C047", "name": "眼压测量", "price_range": (20, 40), "unit": "次"},
        {"id": "C048", "name": "眼底检查", "price_range": (30, 60), "unit": "次"},
        {"id": "C049", "name": "验光配镜", "price_range": (50, 200), "unit": "次"},
    ],
    "D013": [  # 耳鼻喉科
        {"id": "C050", "name": "鼻内镜检查", "price_range": (80, 150), "unit": "次"},
        {"id": "C051", "name": "喉镜检查", "price_range": (80, 150), "unit": "次"},
        {"id": "C052", "name": "听力测试", "price_range": (50, 100), "unit": "次"},
    ],
    "D014": [  # 口腔科
        {"id": "C053", "name": "口腔检查", "price_range": (20, 50), "unit": "次"},
        {"id": "C054", "name": "洗牙", "price_range": (100, 200), "unit": "次"},
        {"id": "C055", "name": "牙片拍摄", "price_range": (30, 60), "unit": "次"},
    ],
    "D015": [  # 皮肤科
        {"id": "C056", "name": "皮肤检查", "price_range": (20, 50), "unit": "次"},
        {"id": "C057", "name": "激光治疗", "price_range": (100, 500), "unit": "次"},
        {"id": "C058", "name": "冷冻治疗", "price_range": (50, 150), "unit": "次"},
    ],
    "D016": [  # 中医科
        {"id": "C059", "name": "中医诊疗", "price_range": (30, 80), "unit": "次"},
        {"id": "C060", "name": "针灸治疗", "price_range": (40, 80), "unit": "次"},
        {"id": "C061", "name": "推拿治疗", "price_range": (50, 100), "unit": "次"},
        {"id": "C062", "name": "拔罐治疗", "price_range": (20, 50), "unit": "次"},
    ],
    "D017": [  # 康复科
        {"id": "C063", "name": "康复评定", "price_range": (50, 100), "unit": "次"},
        {"id": "C064", "name": "物理治疗", "price_range": (30, 80), "unit": "次"},
        {"id": "C065", "name": "作业治疗", "price_range": (40, 80), "unit": "次"},
    ],
    "D018": [  # 麻醉科
        {"id": "C066", "name": "麻醉监测", "price_range": (100, 300), "unit": "小时"},
        {"id": "C067", "name": "术后镇痛", "price_range": (100, 300), "unit": "次"},
    ],
    "D019": [  # 检验科
        {"id": "C068", "name": "血常规", "price_range": (20, 40), "unit": "项"},
        {"id": "C069", "name": "尿常规", "price_range": (15, 30), "unit": "项"},
        {"id": "C070", "name": "生化全套", "price_range": (150, 300), "unit": "项"},
        {"id": "C071", "name": "凝血功能", "price_range": (50, 100), "unit": "项"},
        {"id": "C072", "name": "免疫检测", "price_range": (50, 200), "unit": "项"},
    ],
    "D020": [  # 放射科
        {"id": "C073", "name": "X线摄片", "price_range": (50, 100), "unit": "次"},
        {"id": "C074", "name": "CT扫描", "price_range": (200, 500), "unit": "次"},
        {"id": "C075", "name": "MRI扫描", "price_range": (400, 800), "unit": "次"},
        {"id": "C076", "name": "造影检查", "price_range": (300, 800), "unit": "次"},
    ],
    "D021": [  # 超声科
        {"id": "C077", "name": "腹部彩超", "price_range": (80, 150), "unit": "次"},
        {"id": "C078", "name": "浅表器官彩超", "price_range": (60, 120), "unit": "次"},
        {"id": "C079", "name": "血管彩超", "price_range": (100, 200), "unit": "次"},
        {"id": "C080", "name": "心脏彩超", "price_range": (120, 250), "unit": "次"},
    ],
    "D022": [  # 心电图室
        {"id": "C081", "name": "常规心电图", "price_range": (30, 60), "unit": "次"},
        {"id": "C082", "name": "动态心电图", "price_range": (150, 300), "unit": "次"},
        {"id": "C083", "name": "心电图运动试验", "price_range": (100, 200), "unit": "次"},
    ],
    "D023": [  # 内镜中心
        {"id": "C084", "name": "胃镜检查", "price_range": (200, 400), "unit": "次"},
        {"id": "C085", "name": "肠镜检查", "price_range": (300, 600), "unit": "次"},
        {"id": "C086", "name": "支气管镜", "price_range": (300, 600), "unit": "次"},
    ],
    "D024": [  # 药剂科
        {"id": "C087", "name": "药品配送费", "price_range": (5, 20), "unit": "次"},
    ],
    "D025": [  # 体检科
        {"id": "C088", "name": "体检套餐A", "price_range": (200, 500), "unit": "次"},
        {"id": "C089", "name": "体检套餐B", "price_range": (500, 1000), "unit": "次"},
        {"id": "C090", "name": "入职体检", "price_range": (100, 300), "unit": "次"},
    ],
}

# 患者ID前缀
PATIENT_ID_PREFIX = "P"


def generate_patient_id(sequence: int) -> str:
    """生成患者ID"""
    return f"{PATIENT_ID_PREFIX}{sequence:08d}"


def generate_charge_id(sequence: int) -> str:
    """生成收费记录ID"""
    return f"CH{sequence:010d}"


def generate_charge_record(
    record_id: int,
    dept_id: str,
    patient_id: str,
    charge_date: datetime,
    is_ghost: bool = False,
    ghost_chain: Optional[List[str]] = None
) -> Dict[str, Any]:
    """生成单条收费记录"""
    dept_info = next((d for d in DEPARTMENTS if d["id"] == dept_id), None)
    if not dept_info:
        raise ValueError(f"Unknown department: {dept_id}")

    items = CHARGE_ITEMS.get(dept_id, [])
    if not items:
        items = random.choice(list(CHARGE_ITEMS.values()))

    item = random.choice(items)
    base_price = random.uniform(item["price_range"][0], item["price_range"][1])

    # 如果是幽灵收费，使用固定金额便于形成对冲
    if is_ghost and ghost_chain:
        base_price = 500.0  # 幽灵收费使用固定金额

    quantity = random.randint(1, 3)
    # 先将单价四舍五入到2位小数，再用它计算总额，避免浮点精度问题
    unit_price = round(base_price, 2)
    total_amount = round(unit_price * quantity, 2)

    return {
        "charge_id": generate_charge_id(record_id),
        "patient_id": patient_id,
        "dept_id": dept_id,
        "dept_name": dept_info["name"],
        "charge_item_id": item["id"],
        "charge_item_name": item["name"],
        "unit_price": unit_price,
        "quantity": quantity,
        "total_amount": total_amount,
        "charge_date": charge_date.strftime("%Y-%m-%d %H:%M:%S"),
        "charge_type": "幽灵对冲" if is_ghost else "正常",
        "ghost_chain": "|".join(ghost_chain) if ghost_chain else ""
    }


def generate_normal_records(
    num_records: int,
    start_date: datetime,
    end_date: datetime
) -> List[Dict[str, Any]]:
    """生成正常收费记录"""
    records = []
    date_range = (end_date - start_date).total_seconds()

    for i in range(num_records):
        random_seconds = random.randint(0, int(date_range))
        charge_date = start_date + timedelta(seconds=random_seconds)

        dept = random.choice(DEPARTMENTS)
        patient_id = generate_patient_id(random.randint(1, 500))

        record = generate_charge_record(
            record_id=i + 1,
            dept_id=dept["id"],
            patient_id=patient_id,
            charge_date=charge_date,
            is_ghost=False
        )
        records.append(record)

    return records


def generate_ghost_hedge_chain(
    chain_length: int = 4,
    amount: float = 500.0
) -> tuple[List[Dict[str, Any]], List[str]]:
    """
    生成幽灵对冲链
    例如：A科收费 -> B科收费 -> C科收费 -> A科收费（形成闭环）
    返回：收费记录列表，对冲链描述
    """
    # 选择形成环的科室（至少需要3个不同科室）
    if chain_length < 3:
        chain_length = 3

    selected_depts = random.sample(DEPARTMENTS, min(chain_length, len(DEPARTMENTS)))
    chain_depts = selected_depts[:chain_length]

    # 幽灵对冲链：第一科室收取后续科室执行的费用
    # 模拟"挂A科收B科费用"的情况
    ghost_records = []
    base_date = datetime.now() - timedelta(days=random.randint(1, 30))
    patient_id = generate_patient_id(random.randint(1000, 2000))

    chain_description = []

    for i, dept in enumerate(chain_depts):
        # 下一个科室（形成闭环）
        next_dept = chain_depts[(i + 1) % chain_length]

        items = CHARGE_ITEMS.get(dept["id"], [])
        if items:
            item = random.choice(items)
        else:
            item = {"id": "C999", "name": "综合收费", "price_range": (100, 500), "unit": "次"}

        charge_date = base_date + timedelta(hours=i)

        # 幽灵收费：本科室收取下一个科室的费用
        record = {
            "charge_id": generate_charge_id(100000 + i),
            "patient_id": patient_id,
            "dept_id": dept["id"],
            "dept_name": dept["name"],
            "charge_item_id": item["id"],
            "charge_item_name": f"[幽灵] {next_dept['name']}执行项目",
            "unit_price": amount,
            "quantity": 1,
            "total_amount": amount,
            "charge_date": charge_date.strftime("%Y-%m-%d %H:%M:%S"),
            "charge_type": "幽灵对冲",
            "ghost_chain": "->".join([d["name"] for d in chain_depts])
        }
        ghost_records.append(record)
        chain_description.append(f"{dept['name']}(收{next_dept['name']}费用)")

    return ghost_records, chain_description


def generate_dataset(
    normal_ratio: float = 0.95,
    ghost_hedge_count: int = 10,
    chain_length: int = 4,
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None
) -> List[Dict[str, Any]]:
    """
    生成完整数据集

    Args:
        normal_ratio: 正常记录比例（0-1）
        ghost_hedge_count: 幽灵对冲链数量
        chain_length: 每条对冲链的科室数量
        start_date: 数据开始日期
        end_date: 数据结束日期
    """
    if start_date is None:
        start_date = datetime.now() - timedelta(days=90)
    if end_date is None:
        end_date = datetime.now()

    # 计算总记录数（正常记录占总记录的normal_ratio）
    # ghost_hedge_count * chain_length = 幽灵记录数
    ghost_record_count = ghost_hedge_count * chain_length
    total_records = int(ghost_record_count / (1 - normal_ratio))
    normal_record_count = total_records - ghost_record_count

    print(f"生成数据集:")
    print(f"  - 正常记录: {normal_record_count}")
    print(f"  - 幽灵对冲链: {ghost_hedge_count} 条")
    print(f"  - 每条链科室数: {chain_length}")
    print(f"  - 幽灵记录总数: {ghost_record_count}")
    print(f"  - 总记录数: {total_records}")

    # 生成正常记录
    records = generate_normal_records(normal_record_count, start_date, end_date)

    # 生成幽灵对冲记录
    ghost_chains = []
    for i in range(ghost_hedge_count):
        ghost_records, chain_desc = generate_ghost_hedge_chain(
            chain_length=chain_length,
            amount=random.uniform(300, 800)
        )
        records.extend(ghost_records)
        ghost_chains.append({
            "chain_id": i + 1,
            "description": " -> ".join(chain_desc),
            "record_count": len(ghost_records)
        })

    # 按时间排序
    records.sort(key=lambda x: x["charge_date"])

    # 重新编号
    for i, record in enumerate(records):
        record["charge_id"] = generate_charge_id(i + 1)

    return records


def export_to_csv(records: List[Dict[str, Any]], output_path: str) -> None:
    """导出为CSV格式"""
    if not records:
        return

    fieldnames = [
        "charge_id", "patient_id", "dept_id", "dept_name",
        "charge_item_id", "charge_item_name", "unit_price",
        "quantity", "total_amount", "charge_date",
        "charge_type", "ghost_chain"
    ]

    with open(output_path, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(records)

    print(f"已导出 CSV: {output_path}")


def export_to_json(records: List[Dict[str, Any]], output_path: str) -> None:
    """导出为JSON格式"""
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(records, f, ensure_ascii=False, indent=2)

    print(f"已导出 JSON: {output_path}")


def main():
    parser = argparse.ArgumentParser(description="HIS收费数据生成器")
    parser.add_argument(
        "--output", "-o",
        default=".",
        help="输出目录路径"
    )
    parser.add_argument(
        "--normal-ratio", "-r",
        type=float,
        default=0.95,
        help="正常记录比例 (0-1)，默认 0.95"
    )
    parser.add_argument(
        "--ghost-count", "-g",
        type=int,
        default=10,
        help="幽灵对冲链数量，默认 10"
    )
    parser.add_argument(
        "--chain-length", "-l",
        type=int,
        default=4,
        help="每条对冲链的科室数量，默认 4"
    )
    parser.add_argument(
        "--format", "-f",
        choices=["csv", "json", "both"],
        default="both",
        help="输出格式，默认 both"
    )
    parser.add_argument(
        "--seed", "-s",
        type=int,
        default=None,
        help="随机种子，用于复现"
    )

    args = parser.parse_args()

    if args.seed is not None:
        random.seed(args.seed)
        print(f"使用随机种子: {args.seed}")

    # 生成数据
    records = generate_dataset(
        normal_ratio=args.normal_ratio,
        ghost_hedge_count=args.ghost_count,
        chain_length=args.chain_length
    )

    # 确保输出目录存在
    output_dir = Path(args.output)
    output_dir.mkdir(parents=True, exist_ok=True)

    # 导出
    if args.format in ["csv", "both"]:
        csv_path = output_dir / "charges.csv"
        export_to_csv(records, str(csv_path))

    if args.format in ["json", "both"]:
        json_path = output_dir / "charges.json"
        export_to_json(records, str(json_path))

    # 统计信息
    total_amount = sum(r["total_amount"] for r in records)
    ghost_records = [r for r in records if r["charge_type"] == "幽灵对冲"]
    ghost_amount = sum(r["total_amount"] for r in ghost_records)

    print(f"\n统计信息:")
    print(f"  - 总记录数: {len(records)}")
    print(f"  - 幽灵记录数: {len(ghost_records)}")
    print(f"  - 总金额: {total_amount:.2f} 元")
    print(f"  - 幽灵金额: {ghost_amount:.2f} 元")
    print(f"  - 幽灵金额占比: {ghost_amount/total_amount*100:.2f}%")


if __name__ == "__main__":
    main()
