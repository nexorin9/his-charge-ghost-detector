"""
数据加载器单元测试
"""

import csv
import json
import tempfile
import os
from pathlib import Path

import pytest

# 添加src目录到Python路径
import sys
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from his_charge_ghost.data_loader import (
    DataLoader,
    DataValidationError,
    load_charge_data,
    REQUIRED_FIELDS,
)


class TestDataLoaderCSV:
    """CSV加载测试"""

    def setup_method(self):
        """每个测试方法前创建临时文件"""
        self.temp_dir = tempfile.mkdtemp()
        self.loader = DataLoader()

    def teardown_method(self):
        """清理临时文件"""
        import shutil
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def _create_csv_file(self, content: str) -> str:
        """创建临时CSV文件"""
        file_path = os.path.join(self.temp_dir, "test.csv")
        with open(file_path, 'w', encoding='utf-8', newline='') as f:
            f.write(content)
        return file_path

    def _create_valid_record(self) -> dict:
        """创建有效的收费记录"""
        return {
            "charge_id": "CH0000000001",
            "patient_id": "P00000001",
            "dept_id": "D001",
            "dept_name": "心内科",
            "charge_item_id": "C001",
            "charge_item_name": "心电图检查",
            "unit_price": "50.0",
            "quantity": "1",
            "total_amount": "50.0",
            "charge_date": "2024-01-01 10:00:00",
            "charge_type": "正常",
            "ghost_chain": "",
        }

    def test_load_valid_csv(self):
        """测试加载有效CSV"""
        record = self._create_valid_record()
        fieldnames = list(record.keys())
        content = ",".join(fieldnames) + "\n" + ",".join(str(record[k]) for k in fieldnames)

        file_path = self._create_csv_file(content)
        records, errors = self.loader.load_csv(file_path)

        assert len(errors) == 0
        assert len(records) == 1
        assert records[0]["charge_id"] == "CH0000000001"
        assert records[0]["dept_id"] == "D001"
        assert records[0]["unit_price"] == 50.0
        assert records[0]["quantity"] == 1

    def test_load_csv_missing_required_field(self):
        """测试缺少必填字段"""
        record = self._create_valid_record()
        del record["dept_id"]  # 删除必填字段

        fieldnames = list(record.keys())
        content = ",".join(fieldnames) + "\n" + ",".join(str(record[k]) for k in fieldnames)

        file_path = self._create_csv_file(content)
        records, errors = self.loader.load_csv(file_path)

        assert len(records) == 0
        assert any("dept_id" in err for err in errors)

    def test_load_csv_invalid_amount(self):
        """测试金额不一致"""
        record = self._create_valid_record()
        record["unit_price"] = "50.0"
        record["quantity"] = "1"
        record["total_amount"] = "100.0"  # 不匹配

        fieldnames = list(record.keys())
        content = ",".join(fieldnames) + "\n" + ",".join(str(record[k]) for k in fieldnames)

        file_path = self._create_csv_file(content)
        records, errors = self.loader.load_csv(file_path)

        assert len(records) == 0
        assert any("金额不一致" in err for err in errors)

    def test_load_csv_invalid_date_format(self):
        """测试日期格式错误"""
        record = self._create_valid_record()
        record["charge_date"] = "2024/01/01"  # 错误格式

        fieldnames = list(record.keys())
        content = ",".join(fieldnames) + "\n" + ",".join(str(record[k]) for k in fieldnames)

        file_path = self._create_csv_file(content)
        records, errors = self.loader.load_csv(file_path)

        assert len(records) == 0
        assert any("日期格式错误" in err for err in errors)

    def test_load_csv_file_not_found(self):
        """测试文件不存在"""
        records, errors = self.loader.load_csv("/nonexistent/file.csv")

        assert len(records) == 0
        assert any("文件不存在" in err for err in errors)

    def test_load_csv_auto_date_correction(self):
        """测试日期自动校正"""
        record = self._create_valid_record()
        record["charge_date"] = "2024-01-01"  # 只有日期，没有时间

        fieldnames = list(record.keys())
        content = ",".join(fieldnames) + "\n" + ",".join(str(record[k]) for k in fieldnames)

        file_path = self._create_csv_file(content)
        records, errors = self.loader.load_csv(file_path)

        assert len(errors) == 0
        assert records[0]["charge_date"] == "2024-01-01 00:00:00"


class TestDataLoaderJSON:
    """JSON加载测试"""

    def setup_method(self):
        """每个测试方法前创建临时文件"""
        self.temp_dir = tempfile.mkdtemp()
        self.loader = DataLoader()

    def teardown_method(self):
        """清理临时文件"""
        import shutil
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def _create_json_file(self, data) -> str:
        """创建临时JSON文件"""
        file_path = os.path.join(self.temp_dir, "test.json")
        with open(file_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False)
        return file_path

    def _create_valid_record(self) -> dict:
        """创建有效的收费记录"""
        return {
            "charge_id": "CH0000000001",
            "patient_id": "P00000001",
            "dept_id": "D001",
            "dept_name": "心内科",
            "charge_item_id": "C001",
            "charge_item_name": "心电图检查",
            "unit_price": 50.0,
            "quantity": 1,
            "total_amount": 50.0,
            "charge_date": "2024-01-01 10:00:00",
            "charge_type": "正常",
            "ghost_chain": "",
        }

    def test_load_valid_json_array(self):
        """测试加载JSON数组"""
        records = [self._create_valid_record()]
        file_path = self._create_json_file(records)
        result, errors = self.loader.load_json(file_path)

        assert len(errors) == 0
        assert len(result) == 1
        assert result[0]["charge_id"] == "CH0000000001"

    def test_load_valid_json_with_records_key(self):
        """测试加载带records键的JSON"""
        data = {"records": [self._create_valid_record()]}
        file_path = self._create_json_file(data)
        result, errors = self.loader.load_json(file_path)

        assert len(errors) == 0
        assert len(result) == 1

    def test_load_valid_json_with_data_key(self):
        """测试加载带data键的JSON"""
        data = {"data": [self._create_valid_record()]}
        file_path = self._create_json_file(data)
        result, errors = self.loader.load_json(file_path)

        assert len(errors) == 0
        assert len(result) == 1

    def test_load_json_invalid_format(self):
        """测试无效JSON格式"""
        file_path = self._create_json_file({"invalid": "format"})
        result, errors = self.loader.load_json(file_path)

        assert len(result) == 0
        assert any("JSON格式不正确" in err for err in errors)


class TestDataLoaderMappings:
    """映射功能测试"""

    def setup_method(self):
        self.loader = DataLoader()

    def _load_simple_data(self):
        """加载简单测试数据"""
        records = [
            {
                "charge_id": "CH001",
                "patient_id": "P001",
                "dept_id": "D001",
                "dept_name": "心内科",
                "charge_item_id": "C001",
                "charge_item_name": "心电图",
                "unit_price": 50.0,
                "quantity": 1,
                "total_amount": 50.0,
                "charge_date": "2024-01-01 10:00:00",
            },
            {
                "charge_id": "CH002",
                "patient_id": "P001",
                "dept_id": "D001",
                "dept_name": "心内科",
                "charge_item_id": "C002",
                "charge_item_name": "心脏彩超",
                "unit_price": 150.0,
                "quantity": 1,
                "total_amount": 150.0,
                "charge_date": "2024-01-01 11:00:00",
            },
            {
                "charge_id": "CH003",
                "patient_id": "P002",
                "dept_id": "D002",
                "dept_name": "呼吸内科",
                "charge_item_id": "C001",  # C001也在D001收费
                "charge_item_name": "心电图",
                "unit_price": 50.0,
                "quantity": 1,
                "total_amount": 50.0,
                "charge_date": "2024-01-01 12:00:00",
            },
        ]
        for r in records:
            self.loader.records.append(r)
        self.loader._build_dept_charge_mapping()
        return records

    def test_get_dept_charge_items(self):
        """测试获取科室收费项目"""
        self._load_simple_data()

        items = self.loader.get_dept_charge_items("D001")
        assert len(items) == 2
        item_ids = [i["charge_item_id"] for i in items]
        assert "C001" in item_ids
        assert "C002" in item_ids

    def test_get_charge_item_depts(self):
        """测试获取收费项目科室"""
        self._load_simple_data()

        depts = self.loader.get_charge_item_depts("C001")
        assert len(depts) == 2
        dept_ids = [d["dept_id"] for d in depts]
        assert "D001" in dept_ids
        assert "D002" in dept_ids

    def test_get_cross_dept_items(self):
        """测试获取跨科室收费项目"""
        self._load_simple_data()

        cross_items = self.loader.get_cross_dept_items()
        assert len(cross_items) == 1
        assert cross_items[0]["charge_item_id"] == "C001"
        assert cross_items[0]["dept_count"] == 2

    def test_get_statistics(self):
        """测试统计信息"""
        self._load_simple_data()

        stats = self.loader.get_statistics()
        assert stats["total_records"] == 3
        assert stats["total_amount"] == 250.0
        assert stats["dept_count"] == 2
        assert stats["charge_item_count"] == 2


class TestDataLoaderFilter:
    """筛选功能测试"""

    def setup_method(self):
        self.loader = DataLoader()
        self.records = [
            {
                "charge_id": "CH001",
                "patient_id": "P001",
                "dept_id": "D001",
                "dept_name": "心内科",
                "charge_item_id": "C001",
                "charge_item_name": "心电图",
                "unit_price": 50.0,
                "quantity": 1,
                "total_amount": 50.0,
                "charge_date": "2024-01-01 10:00:00",
            },
            {
                "charge_id": "CH002",
                "patient_id": "P002",
                "dept_id": "D002",
                "dept_name": "呼吸内科",
                "charge_item_id": "C002",
                "charge_item_name": "胸片",
                "unit_price": 60.0,
                "quantity": 1,
                "total_amount": 60.0,
                "charge_date": "2024-01-02 10:00:00",
            },
            {
                "charge_id": "CH003",
                "patient_id": "P003",
                "dept_id": "D001",
                "dept_name": "心内科",
                "charge_item_id": "C003",
                "charge_item_name": "心脏彩超",
                "unit_price": 150.0,
                "quantity": 1,
                "total_amount": 150.0,
                "charge_date": "2024-01-03 10:00:00",
            },
        ]
        for r in self.records:
            self.loader.records.append(r)

    def test_filter_by_dept(self):
        """测试按科室筛选"""
        filtered = self.loader.filter_by_dept("D001")
        assert len(filtered) == 2
        assert all(r["dept_id"] == "D001" for r in filtered)

    def test_filter_by_date_range(self):
        """测试按日期范围筛选"""
        filtered = self.loader.filter_by_date_range("2024-01-01", "2024-01-02")
        assert len(filtered) == 2
        assert filtered[0]["charge_id"] == "CH001"
        assert filtered[1]["charge_id"] == "CH002"

    def test_get_dept_summary(self):
        """测试科室汇总"""
        summary = self.loader.get_dept_summary()
        assert len(summary) == 2
        assert summary["D001"]["record_count"] == 2
        assert summary["D001"]["total_amount"] == 200.0
        assert summary["D002"]["record_count"] == 1


class TestLoadChargeDataFunction:
    """便捷函数测试"""

    def setup_method(self):
        self.temp_dir = tempfile.mkdtemp()

    def teardown_method(self):
        import shutil
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def _create_csv_file(self, records: list) -> str:
        """创建临时CSV文件"""
        file_path = os.path.join(self.temp_dir, "test.csv")
        if records:
            with open(file_path, 'w', encoding='utf-8', newline='') as f:
                writer = csv.DictWriter(f, fieldnames=records[0].keys())
                writer.writeheader()
                writer.writerows(records)
        return file_path

    def test_load_charge_data_valid_csv(self):
        """测试便捷函数加载CSV"""
        records = [
            {
                "charge_id": "CH001",
                "patient_id": "P001",
                "dept_id": "D001",
                "dept_name": "心内科",
                "charge_item_id": "C001",
                "charge_item_name": "心电图",
                "unit_price": "50.0",
                "quantity": "1",
                "total_amount": "50.0",
                "charge_date": "2024-01-01 10:00:00",
            }
        ]
        file_path = self._create_csv_file(records)
        result, errors = load_charge_data(file_path)

        assert len(errors) == 0
        assert len(result) == 1

    def test_load_charge_data_auto_format(self):
        """测试自动识别文件格式"""
        records = [
            {
                "charge_id": "CH001",
                "patient_id": "P001",
                "dept_id": "D001",
                "dept_name": "心内科",
                "charge_item_id": "C001",
                "charge_item_name": "心电图",
                "unit_price": "50.0",
                "quantity": "1",
                "total_amount": "50.0",
                "charge_date": "2024-01-01 10:00:00",
            }
        ]

        # CSV
        csv_path = self._create_csv_file(records)
        result, _ = load_charge_data(csv_path)
        assert len(result) == 1

        # JSON
        json_path = os.path.join(self.temp_dir, "test.json")
        with open(json_path, 'w', encoding='utf-8') as f:
            json.dump(records, f)
        result, _ = load_charge_data(json_path)
        assert len(result) == 1

    def test_load_charge_data_unsupported_format(self):
        """测试不支持的文件格式"""
        file_path = os.path.join(self.temp_dir, "test.txt")
        with open(file_path, 'w', encoding='utf-8') as f:
            f.write("dummy")

        result, errors = load_charge_data(file_path)
        assert len(result) == 0
        assert any("不支持的文件格式" in err for err in errors)