"""
HIS收费数据加载器
支持CSV/JSON格式的收费数据加载、验证和解析
"""

import csv
import json
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime


# 必填字段列表
REQUIRED_FIELDS = [
    "charge_id",
    "patient_id",
    "dept_id",
    "dept_name",
    "charge_item_id",
    "charge_item_name",
    "unit_price",
    "quantity",
    "total_amount",
    "charge_date",
]

# 字段类型定义
FIELD_TYPES = {
    "charge_id": str,
    "patient_id": str,
    "dept_id": str,
    "dept_name": str,
    "charge_item_id": str,
    "charge_item_name": str,
    "unit_price": float,
    "quantity": int,
    "total_amount": float,
    "charge_date": str,
    "charge_type": str,
    "ghost_chain": str,
}


class DataValidationError(Exception):
    """数据验证错误"""
    pass


class DataLoader:
    """HIS收费数据加载器"""

    def __init__(self):
        self.records: List[Dict[str, Any]] = []
        self.dept_charge_map: Dict[str, List[Dict[str, Any]]] = {}
        self.charge_dept_map: Dict[str, List[Dict[str, Any]]] = {}
        self.errors: List[str] = []

    def load_csv(self, file_path: str) -> Tuple[List[Dict[str, Any]], List[str]]:
        """
        从CSV文件加载收费数据

        Args:
            file_path: CSV文件路径

        Returns:
            (记录列表, 错误列表)
        """
        errors = []
        records = []

        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                for row_num, row in enumerate(reader, start=2):  # start=2 因为第1行是表头
                    try:
                        record = self._parse_and_validate_row(row, row_num)
                        records.append(record)
                    except DataValidationError as e:
                        errors.append(f"第{row_num}行: {str(e)}")
        except FileNotFoundError:
            errors.append(f"文件不存在: {file_path}")
            return [], errors
        except Exception as e:
            errors.append(f"读取文件失败: {str(e)}")
            return [], errors

        self.records = records
        self._build_dept_charge_mapping()
        return records, errors

    def load_json(self, file_path: str) -> Tuple[List[Dict[str, Any]], List[str]]:
        """
        从JSON文件加载收费数据

        Args:
            file_path: JSON文件路径

        Returns:
            (记录列表, 错误列表)
        """
        errors = []
        records = []

        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)

            if isinstance(data, list):
                raw_records = data
            elif isinstance(data, dict) and "records" in data:
                raw_records = data["records"]
            elif isinstance(data, dict) and "data" in data:
                raw_records = data["data"]
            else:
                errors.append("JSON格式不正确，应为数组或包含'records'/'data'键的对象")
                return [], errors

            for idx, item in enumerate(raw_records, start=1):
                try:
                    record = self._parse_and_validate_dict(item, idx)
                    records.append(record)
                except DataValidationError as e:
                    errors.append(f"第{idx}条: {str(e)}")

        except FileNotFoundError:
            errors.append(f"文件不存在: {file_path}")
            return [], errors
        except json.JSONDecodeError as e:
            errors.append(f"JSON解析失败: {str(e)}")
            return [], errors
        except Exception as e:
            errors.append(f"读取文件失败: {str(e)}")
            return [], errors

        self.records = records
        self._build_dept_charge_mapping()
        return records, errors

    def load(self, file_path: str) -> Tuple[List[Dict[str, Any]], List[str]]:
        """
        自动识别文件格式并加载

        Args:
            file_path: 文件路径

        Returns:
            (记录列表, 错误列表)
        """
        path = Path(file_path)
        suffix = path.suffix.lower()

        if suffix == '.csv':
            return self.load_csv(file_path)
        elif suffix == '.json':
            return self.load_json(file_path)
        else:
            return [], [f"不支持的文件格式: {suffix}，仅支持 .csv 和 .json"]

    def _parse_and_validate_row(self, row: Dict[str, str], row_num: int) -> Dict[str, Any]:
        """解析并验证CSV行"""
        record = {}

        # 检查必填字段
        missing_fields = [f for f in REQUIRED_FIELDS if f not in row or not row[f]]
        if missing_fields:
            raise DataValidationError(f"缺少必填字段: {', '.join(missing_fields)}")

        # 类型转换和验证
        for field, field_type in FIELD_TYPES.items():
            if field in row:
                value = row[field]
                if field in ("unit_price", "total_amount"):
                    try:
                        record[field] = float(value)
                    except ValueError:
                        raise DataValidationError(f"{field}需为数字，当前值: {value}")
                elif field == "quantity":
                    try:
                        record[field] = int(value)
                    except ValueError:
                        raise DataValidationError(f"quantity需为整数，当前值: {value}")
                else:
                    record[field] = str(value).strip()
            elif field in REQUIRED_FIELDS:
                raise DataValidationError(f"缺少必填字段: {field}")

        # 验证金额一致性
        expected_total = round(record["unit_price"] * record["quantity"], 2)
        if abs(record["total_amount"] - expected_total) > 0.01:
            raise DataValidationError(
                f"金额不一致: unit_price({record['unit_price']}) * quantity({record['quantity']}) "
                f"= {expected_total}，但 total_amount = {record['total_amount']}"
            )

        # 验证日期格式
        try:
            datetime.strptime(record["charge_date"], "%Y-%m-%d %H:%M:%S")
        except ValueError:
            try:
                datetime.strptime(record["charge_date"], "%Y-%m-%d")
                record["charge_date"] = record["charge_date"] + " 00:00:00"
            except ValueError:
                raise DataValidationError(f"日期格式错误: {record['charge_date']}，期望 YYYY-MM-DD HH:MM:SS")

        return record

    def _parse_and_validate_dict(self, item: Dict[str, Any], idx: int) -> Dict[str, Any]:
        """解析并验证字典数据"""
        record = {}

        # 检查必填字段
        missing_fields = [f for f in REQUIRED_FIELDS if f not in item or item[f] is None]
        if missing_fields:
            raise DataValidationError(f"缺少必填字段: {', '.join(missing_fields)}")

        # 类型转换和验证
        for field, field_type in FIELD_TYPES.items():
            if field in item:
                value = item[field]
                if value is None:
                    continue
                if field in ("unit_price", "total_amount"):
                    try:
                        record[field] = float(value)
                    except (ValueError, TypeError):
                        raise DataValidationError(f"{field}需为数字，当前值: {value}")
                elif field == "quantity":
                    try:
                        record[field] = int(value)
                    except (ValueError, TypeError):
                        raise DataValidationError(f"quantity需为整数，当前值: {value}")
                else:
                    record[field] = str(value).strip()
            elif field in REQUIRED_FIELDS:
                raise DataValidationError(f"缺少必填字段: {field}")

        # 验证日期格式
        try:
            datetime.strptime(record["charge_date"], "%Y-%m-%d %H:%M:%S")
        except ValueError:
            try:
                datetime.strptime(record["charge_date"], "%Y-%m-%d")
                record["charge_date"] = record["charge_date"] + " 00:00:00"
            except ValueError:
                raise DataValidationError(f"日期格式错误: {record['charge_date']}，期望 YYYY-MM-DD HH:MM:SS")

        return record

    def _build_dept_charge_mapping(self):
        """构建科室-收费项映射"""
        self.dept_charge_map.clear()
        self.charge_dept_map.clear()

        for record in self.records:
            dept_id = record["dept_id"]
            charge_item_id = record["charge_item_id"]

            # 科室 -> 收费项映射
            if dept_id not in self.dept_charge_map:
                self.dept_charge_map[dept_id] = []
            if charge_item_id not in [c["charge_item_id"] for c in self.dept_charge_map[dept_id]]:
                self.dept_charge_map[dept_id].append({
                    "charge_item_id": charge_item_id,
                    "charge_item_name": record["charge_item_name"],
                })

            # 收费项 -> 科室映射
            if charge_item_id not in self.charge_dept_map:
                self.charge_dept_map[charge_item_id] = []
            if dept_id not in [d["dept_id"] for d in self.charge_dept_map[charge_item_id]]:
                self.charge_dept_map[charge_item_id].append({
                    "dept_id": dept_id,
                    "dept_name": record["dept_name"],
                })

    def get_dept_charge_items(self, dept_id: str) -> List[Dict[str, Any]]:
        """获取指定科室的收费项目列表"""
        return self.dept_charge_map.get(dept_id, [])

    def get_charge_item_depts(self, charge_item_id: str) -> List[Dict[str, Any]]:
        """获取指定收费项目所属的科室列表"""
        return self.charge_dept_map.get(charge_item_id, [])

    def get_cross_dept_items(self) -> List[Dict[str, Any]]:
        """
        获取跨科室使用的收费项目
        （即在多个科室都有收费记录的收费项目）
        """
        cross_dept_items = []
        for charge_item_id, depts in self.charge_dept_map.items():
            if len(depts) > 1:
                cross_dept_items.append({
                    "charge_item_id": charge_item_id,
                    "dept_count": len(depts),
                    "depts": depts
                })
        return cross_dept_items

    def get_statistics(self) -> Dict[str, Any]:
        """获取数据统计信息"""
        if not self.records:
            return {
                "total_records": 0,
                "total_amount": 0.0,
                "dept_count": 0,
                "charge_item_count": 0,
            }

        total_amount = sum(r["total_amount"] for r in self.records)
        dept_ids = set(r["dept_id"] for r in self.records)
        charge_item_ids = set(r["charge_item_id"] for r in self.records)

        return {
            "total_records": len(self.records),
            "total_amount": round(total_amount, 2),
            "dept_count": len(dept_ids),
            "charge_item_count": len(charge_item_ids),
            "dept_ids": sorted(list(dept_ids)),
            "charge_item_ids": sorted(list(charge_item_ids)),
        }

    def filter_by_dept(self, dept_id: str) -> List[Dict[str, Any]]:
        """筛选指定科室的收费记录"""
        return [r for r in self.records if r["dept_id"] == dept_id]

    def filter_by_date_range(
        self,
        start_date: str,
        end_date: str
    ) -> List[Dict[str, Any]]:
        """按日期范围筛选"""
        start_dt = datetime.strptime(start_date, "%Y-%m-%d")
        end_dt = datetime.strptime(end_date, "%Y-%m-%d %H:%M:%S") if " " in end_date else datetime.strptime(end_date, "%Y-%m-%d") + timedelta(days=1)

        return [
            r for r in self.records
            if start_dt <= datetime.strptime(r["charge_date"], "%Y-%m-%d %H:%M:%S") <= end_dt
        ]

    def get_dept_summary(self) -> Dict[str, Dict[str, Any]]:
        """获取各科室收费汇总"""
        summary: Dict[str, Dict[str, Any]] = {}

        for record in self.records:
            dept_id = record["dept_id"]
            if dept_id not in summary:
                summary[dept_id] = {
                    "dept_id": dept_id,
                    "dept_name": record["dept_name"],
                    "record_count": 0,
                    "total_amount": 0.0,
                    "charge_items": set(),
                }

            summary[dept_id]["record_count"] += 1
            summary[dept_id]["total_amount"] += record["total_amount"]
            summary[dept_id]["charge_items"].add(record["charge_item_id"])

        # 转换set为count
        for dept_id in summary:
            summary[dept_id]["charge_item_count"] = len(summary[dept_id]["charge_items"])
            del summary[dept_id]["charge_items"]

        return summary


from datetime import timedelta


def load_charge_data(file_path: str) -> Tuple[List[Dict[str, Any]], List[str]]:
    """
    便捷函数：加载收费数据

    Args:
        file_path: 数据文件路径（CSV或JSON）

    Returns:
        (记录列表, 错误列表)
    """
    loader = DataLoader()
    return loader.load(file_path)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="HIS收费数据加载器")
    parser.add_argument("file", help="数据文件路径")
    parser.add_argument("--stats", action="store_true", help="显示统计信息")
    parser.add_argument("--cross-dept", action="store_true", help="显示跨科室收费项目")

    args = parser.parse_args()

    loader = DataLoader()
    records, errors = loader.load(args.file)

    if errors:
        print("加载过程中的错误:")
        for err in errors:
            print(f"  - {err}")

    if records:
        print(f"成功加载 {len(records)} 条记录")

        if args.stats:
            stats = loader.get_statistics()
            print("\n统计信息:")
            for key, value in stats.items():
                print(f"  {key}: {value}")

        if args.cross_dept:
            cross_items = loader.get_cross_dept_items()
            print(f"\n跨科室收费项目 ({len(cross_items)} 个):")
            for item in cross_items:
                print(f"  {item['charge_item_id']}: 在 {item['dept_count']} 个科室使用")
    else:
        print("未加载到任何记录")