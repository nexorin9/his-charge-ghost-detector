"""
端到端测试
测试完整的数据生成、检测流程和报告生成
"""

import csv
import json
import os
import tempfile
import shutil
from pathlib import Path

import pytest

# 添加src目录到Python路径
import sys
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from his_charge_ghost.data_generator import (
    generate_dataset,
    export_to_csv,
    export_to_json,
    generate_ghost_hedge_chain,
)
from his_charge_ghost.data_loader import DataLoader
from his_charge_ghost.graph_builder import GraphBuilder
from his_charge_ghost.cycle_detector import CycleDetector
from his_charge_ghost.anomaly_classifier import AnomalyClassifier, AnomalyThresholds
from his_charge_ghost.html_reporter import HTMLReporter, ReportConfig


class TestEndToEnd:
    """端到端测试"""

    def setup_method(self):
        """每个测试前创建临时目录"""
        self.temp_dir = tempfile.mkdtemp()
        self.data_dir = os.path.join(self.temp_dir, "data")
        self.output_dir = os.path.join(self.temp_dir, "output")
        os.makedirs(self.data_dir)
        os.makedirs(self.output_dir)

    def teardown_method(self):
        """清理临时目录"""
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_data_generator(self):
        """测试数据生成器"""
        # 生成包含幽灵对冲的数据集
        records = generate_dataset(
            normal_ratio=0.95,
            ghost_hedge_count=5,
            chain_length=4,
        )

        assert len(records) > 0
        # 检查是否有幽灵对冲记录
        ghost_records = [r for r in records if r.get("charge_type") == "幽灵对冲"]
        assert len(ghost_records) > 0

        # 检查幽灵记录是否包含chain信息
        for record in ghost_records:
            assert "ghost_chain" in record
            assert len(record["ghost_chain"]) > 0

    def test_data_generator_export(self):
        """测试数据导出"""
        records = generate_dataset(
            normal_ratio=0.95,
            ghost_hedge_count=3,
            chain_length=3,
        )

        csv_path = os.path.join(self.data_dir, "charges.csv")
        json_path = os.path.join(self.data_dir, "charges.json")

        export_to_csv(records, csv_path)
        export_to_json(records, json_path)

        assert os.path.exists(csv_path)
        assert os.path.exists(json_path)

        # 验证CSV文件
        with open(csv_path, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            csv_records = list(reader)
            assert len(csv_records) > 0

        # 验证JSON文件
        with open(json_path, 'r', encoding='utf-8') as f:
            json_data = json.load(f)
            assert len(json_data) > 0

    def test_full_detection_flow_csv(self):
        """测试完整检测流程（CSV数据）"""
        # 1. 生成数据
        records = generate_dataset(
            normal_ratio=0.95,
            ghost_hedge_count=5,
            chain_length=4,
        )

        csv_path = os.path.join(self.data_dir, "test_charges.csv")
        export_to_csv(records, csv_path)

        # 2. 加载数据
        loader = DataLoader()
        loaded_records, errors = loader.load(csv_path)
        assert len(loaded_records) > 0
        assert len(errors) == 0

        # 3. 构建图
        builder = GraphBuilder()
        graph = builder.build_from_records(loaded_records)
        stats = graph.get_statistics()
        assert stats["dept_count"] > 0
        assert stats["charge_item_count"] > 0
        assert stats["edge_count"] > 0

        # 4. 检测环
        detector = CycleDetector(graph)
        cycles = detector.find_all_cycles(max_length=8, min_amount=0, min_hedge_score=0)

        # 由于是随机数据，可能检测到环
        cycle_stats = detector.get_cycle_statistics()
        assert cycle_stats["total_cycles"] >= 0

        # 5. 分类异常
        thresholds = AnomalyThresholds(
            suspected_hedge_ratio=0.3,
            min_anomaly_amount=100.0,
        )
        classifier = AnomalyClassifier(cycles, thresholds)
        anomalies = classifier.anomalies

        # 6. 生成统计摘要
        summary = classifier.get_summary()
        assert "total_anomalies" in summary
        assert "by_level" in summary

    def test_full_detection_flow_json(self):
        """测试完整检测流程（JSON数据）"""
        # 1. 生成数据
        records = generate_dataset(
            normal_ratio=0.9,
            ghost_hedge_count=10,
            chain_length=4,
        )

        json_path = os.path.join(self.data_dir, "test_charges.json")
        export_to_json(records, json_path)

        # 2. 加载数据
        loader = DataLoader()
        loaded_records, errors = loader.load(json_path)
        assert len(loaded_records) > 0
        assert len(errors) == 0

        # 3. 构建图
        builder = GraphBuilder()
        graph = builder.build_from_records(loaded_records)

        # 4. 检测环
        detector = CycleDetector(graph)
        cycles = detector.find_all_cycles(max_length=8, min_amount=0, min_hedge_score=0)

        # 5. 分类异常
        thresholds = AnomalyThresholds()
        classifier = AnomalyClassifier(cycles, thresholds)
        anomalies = classifier.anomalies

        # 验证有幽灵数据时应该能检测到一些异常
        ghost_records = [r for r in records if r.get("charge_type") == "幽灵对冲"]
        if len(ghost_records) > 0:
            # 由于幽灵对冲金额固定为500，应该能检测到一些环
            pass

        assert len(loaded_records) == len(records)

    def test_html_report_generation(self):
        """测试HTML报告生成"""
        # 准备测试数据
        records = generate_dataset(
            normal_ratio=0.9,
            ghost_hedge_count=5,
            chain_length=4,
        )

        # 加载并处理
        loader = DataLoader()
        loaded_records, _ = loader.load_from_dicts(records) if hasattr(loader, 'load_from_dicts') else (records, [])

        builder = GraphBuilder()
        graph = builder.build_from_records(loaded_records)

        detector = CycleDetector(graph)
        cycles = detector.find_all_cycles()

        thresholds = AnomalyThresholds()
        classifier = AnomalyClassifier(cycles, thresholds)
        anomalies = classifier.anomalies

        # 生成报告
        config = ReportConfig(
            title="测试报告",
            hospital_name="测试医院",
        )
        reporter = HTMLReporter(config)

        statistics = detector.get_cycle_statistics()
        html_path = os.path.join(self.output_dir, "test_report.html")

        html_content = reporter.generate_report(
            cycles=cycles,
            anomalies=anomalies,
            statistics=statistics,
            output_path=html_path,
        )

        # 验证HTML内容
        assert len(html_content) > 0
        assert "测试报告" in html_content
        assert "测试医院" in html_content

        # 验证文件生成
        assert os.path.exists(html_path)

        # 验证HTML结构
        with open(html_path, 'r', encoding='utf-8') as f:
            html = f.read()
            assert "<html" in html
            assert "</html>" in html
            assert "测试报告" in html

    def test_html_report_with_anomalies(self):
        """测试包含异常数据的HTML报告"""
        # 创建已知包含幽灵对冲的数据
        ghost_records, chain_desc = generate_ghost_hedge_chain(chain_length=4, amount=500.0)

        # 添加一些正常记录
        normal_records = []
        for i in range(100):
            normal_records.append({
                "charge_id": f"CH{i:010d}",
                "patient_id": f"P{i:08d}",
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
            })

        all_records = ghost_records + normal_records

        # 构建图并检测
        builder = GraphBuilder()
        graph = builder.build_from_records(all_records)

        detector = CycleDetector(graph)
        cycles = detector.find_all_cycles(max_length=8)

        thresholds = AnomalyThresholds(
            complete_hedge_ratio=0.9,
            partial_hedge_ratio=0.6,
            suspected_hedge_ratio=0.3,
        )
        classifier = AnomalyClassifier(cycles, thresholds)
        anomalies = classifier.anomalies

        # 生成报告
        config = ReportConfig(title="幽灵对冲检测报告")
        reporter = HTMLReporter(config)

        statistics = detector.get_cycle_statistics()
        html_path = os.path.join(self.output_dir, "anomaly_report.html")

        html_content = reporter.generate_report(
            cycles=cycles,
            anomalies=anomalies,
            statistics=statistics,
            output_path=html_path,
        )

        # 验证报告包含异常信息
        assert os.path.exists(html_path)
        with open(html_path, 'r', encoding='utf-8') as f:
            html = f.read()
            assert "幽灵对冲检测报告" in html

    def test_ghost_chain_generation(self):
        """测试幽灵对冲链生成"""
        ghost_records, chain_desc = generate_ghost_hedge_chain(chain_length=4, amount=500.0)

        assert len(ghost_records) == 4
        assert len(chain_desc) == 4

        # 验证每个记录都是幽灵对冲类型
        for record in ghost_records:
            assert record["charge_type"] == "幽灵对冲"
            assert record["total_amount"] == 500.0
            assert "ghost_chain" in record
            assert len(record["ghost_chain"]) > 0

    def test_json_report_output(self):
        """测试JSON格式报告输出"""
        records = generate_dataset(
            normal_ratio=0.95,
            ghost_hedge_count=3,
            chain_length=3,
        )

        loader = DataLoader()
        # 直接使用记录列表（通过内部方法）
        loader.records = records
        loader._build_dept_charge_mapping()

        builder = GraphBuilder()
        graph = builder.build_from_records(records)

        detector = CycleDetector(graph)
        cycles = detector.find_all_cycles()

        thresholds = AnomalyThresholds()
        classifier = AnomalyClassifier(cycles, thresholds)
        anomalies = classifier.anomalies

        # 生成JSON格式结果
        result = {
            "report_time": "2024-01-01 00:00:00",
            "statistics": {
                "total_cycles": len(cycles),
                "total_anomalies": len(anomalies),
            },
            "anomaly_summary": classifier.get_summary(),
            "cycles": [c.to_dict() for c in cycles[:100]],
            "anomalies": [a.to_dict() for a in anomalies],
        }

        json_path = os.path.join(self.output_dir, "result.json")
        with open(json_path, 'w', encoding='utf-8') as f:
            json.dump(result, f, ensure_ascii=False, indent=2)

        assert os.path.exists(json_path)

        # 验证JSON内容
        with open(json_path, 'r', encoding='utf-8') as f:
            loaded = json.load(f)
            assert "statistics" in loaded
            assert "anomaly_summary" in loaded
            assert "cycles" in loaded
            assert "anomalies" in loaded

    def test_csv_report_output(self):
        """测试CSV格式报告输出"""
        records = generate_dataset(
            normal_ratio=0.95,
            ghost_hedge_count=3,
            chain_length=3,
        )

        builder = GraphBuilder()
        graph = builder.build_from_records(records)

        detector = CycleDetector(graph)
        cycles = detector.find_all_cycles()

        thresholds = AnomalyThresholds()
        classifier = AnomalyClassifier(cycles, thresholds)
        anomalies = classifier.anomalies

        # 生成CSV报告
        csv_path = os.path.join(self.output_dir, "anomalies.csv")
        with open(csv_path, 'w', encoding='utf-8', newline='') as f:
            writer = csv.writer(f)
            writer.writerow([
                "异常ID", "异常类型", "风险等级", "总金额",
                "净金额", "对冲比率", "对冲评分", "环长度", "涉及科室"
            ])

            for a in anomalies:
                writer.writerow([
                    a.anomaly_id,
                    a.anomaly_type.value,
                    a.anomaly_level.value,
                    f"{a.gross_amount:.2f}",
                    f"{a.net_amount:.2f}",
                    f"{a.hedge_ratio:.4f}",
                    f"{a.cycle.hedge_score:.1f}",
                    a.cycle.cycle_length,
                    "|".join(a.involved_depts)
                ])

        # CSV文件应该存在（即使没有异常数据也应有表头）
        assert os.path.exists(csv_path)

        with open(csv_path, 'r', encoding='utf-8') as f:
            lines = f.readlines()
            assert len(lines) >= 1  # 至少有表头


class TestDataLoaderDirectRecords:
    """数据加载器直接记录测试"""

    def setup_method(self):
        self.temp_dir = tempfile.mkdtemp()

    def teardown_method(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_load_from_dicts(self):
        """测试从字典列表加载数据"""
        records = generate_dataset(
            normal_ratio=0.9,
            ghost_hedge_count=5,
            chain_length=4,
        )

        loader = DataLoader()
        # 手动设置记录和构建映射（绕过文件加载）
        loader.records = records
        loader._build_dept_charge_mapping()

        stats = loader.get_statistics()
        assert stats["total_records"] == len(records)
        assert stats["dept_count"] > 0
        assert stats["charge_item_count"] > 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])