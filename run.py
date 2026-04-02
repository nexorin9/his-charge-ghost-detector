#!/usr/bin/env python
"""
HIS收费幽灵对冲检测器 - Python主入口
用图异常检测算法识别跨科室收费对冲模式
"""

import argparse
import json
import sys
import os
from pathlib import Path
from datetime import datetime

# 添加src目录到Python路径
sys.path.insert(0, str(Path(__file__).parent / "src"))

from his_charge_ghost.data_loader import DataLoader
from his_charge_ghost.graph_builder import GraphBuilder
from his_charge_ghost.cycle_detector import CycleDetector
from his_charge_ghost.anomaly_classifier import AnomalyClassifier, AnomalyThresholds
from his_charge_ghost.html_reporter import HTMLReporter, ReportConfig
from his_charge_ghost.llm_reporter import LLMReporter


def load_data(input_path: str, verbose: bool = False) -> tuple:
    """加载收费数据"""
    if verbose:
        print(f"正在加载数据: {input_path}")

    loader = DataLoader()
    records, errors = loader.load(input_path)

    if errors:
        print("数据加载警告:")
        for err in errors[:10]:
            print(f"  - {err}")
        if len(errors) > 10:
            print(f"  ... 共 {len(errors)} 个错误")

    if not records:
        raise ValueError("未能加载任何收费记录")

    if verbose:
        stats = loader.get_statistics()
        print(f"成功加载 {len(records)} 条记录")
        print(f"  科室数: {stats['dept_count']}")
        print(f"  收费项目数: {stats['charge_item_count']}")
        print(f"  总金额: {stats['total_amount']:.2f} 元")

    return loader, records


def build_graph(records: list, verbose: bool = False) -> GraphBuilder:
    """构建收费二部图"""
    if verbose:
        print("正在构建二部图...")

    builder = GraphBuilder()
    graph = builder.build_from_records(records)

    if verbose:
        stats = graph.get_statistics()
        print(f"图构建完成:")
        print(f"  科室节点: {stats['dept_count']}")
        print(f"  收费项目节点: {stats['charge_item_count']}")
        print(f"  边数: {stats['edge_count']}")
        print(f"  总金额: {stats['total_amount']:.2f} 元")

    return builder


def detect_cycles(
    graph,
    max_length: int = 8,
    min_amount: float = 0,
    min_score: float = 0,
    min_cycle_length: int = 3,
    verbose: bool = False,
    parallel: bool = False,
    max_workers: int = None,
    sampled: bool = False,
    sample_ratio: float = 0.3
) -> list:
    """检测资金流环"""
    if verbose:
        if parallel:
            print("正在使用多进程并行检测资金流环...")
        elif sampled:
            print(f"正在使用采样检测资金流环（采样比例: {sample_ratio}）...")
        else:
            print("正在检测资金流环...")

    detector = CycleDetector(graph)

    # 根据选项选择检测方法
    if parallel:
        cycles = detector.find_cycles_parallel(
            max_workers=max_workers,
            max_length=max_length,
            min_amount=min_amount,
            min_hedge_score=min_score,
            min_cycle_length=min_cycle_length
        )
    elif sampled:
        cycles = detector.find_cycles_sampled(
            sample_ratio=sample_ratio,
            max_length=max_length,
            min_amount=min_amount,
            min_hedge_score=min_score,
            min_cycle_length=min_cycle_length
        )
    else:
        cycles = detector.find_all_cycles(
            max_length=max_length,
            min_amount=min_amount,
            min_hedge_score=min_score,
            min_cycle_length=min_cycle_length
        )

    if verbose:
        stats = detector.get_cycle_statistics()
        print(f"环检测完成:")
        print(f"  检测到环总数: {stats['total_cycles']}")
        print(f"  可疑对冲环: {stats['hedge_cycles']}")
        print(f"  环内总金额: {stats['total_amount']:.2f} 元")
        print(f"  平均对冲评分: {stats['avg_hedge_score']:.1f}")

    return cycles, detector


def classify_anomalies(
    cycles: list,
    min_ratio: float = 0.3,
    min_amount: float = 100,
    verbose: bool = False
) -> tuple:
    """分类异常"""
    if verbose:
        print("正在分类异常...")

    thresholds = AnomalyThresholds(
        suspected_hedge_ratio=min_ratio,
        min_anomaly_amount=min_amount
    )
    classifier = AnomalyClassifier(cycles, thresholds)
    anomalies = classifier.anomalies

    if verbose:
        summary = classifier.get_summary()
        print(f"异常分类完成:")
        print(f"  总异常数: {summary['total_anomalies']}")
        print(f"  极高风险: {summary['by_level'].get('critical', 0)}")
        print(f"  高风险: {summary['by_level'].get('high', 0)}")
        print(f"  中等风险: {summary['by_level'].get('medium', 0)}")
        print(f"  低风险: {summary['by_level'].get('low', 0)}")

    return anomalies, classifier


def generate_json_report(
    cycles: list,
    anomalies: list,
    classifier,
    output_path: str,
    verbose: bool = False
):
    """生成JSON格式报告"""
    if verbose:
        print(f"正在生成JSON报告: {output_path}")

    result = {
        "report_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "statistics": {
            "total_cycles": len(cycles),
            "total_anomalies": len(anomalies),
        },
        "anomaly_summary": classifier.get_summary(),
        "cycles": [c.to_dict() for c in cycles[:100]],  # 最多100个
        "anomalies": [a.to_dict() for a in anomalies],
    }

    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    if verbose:
        print(f"JSON报告已保存: {output_path}")


def generate_csv_report(
    anomalies: list,
    output_path: str,
    verbose: bool = False
):
    """生成CSV格式异常报告"""
    if verbose:
        print(f"正在生成CSV报告: {output_path}")

    if not anomalies:
        # 创建空文件带表头
        with open(output_path, 'w', newline='', encoding='utf-8') as f:
            f.write("异常ID,异常类型,风险等级,总金额,净金额,对冲比率,对冲评分,环长度,环路径,涉及科室\n")
        if verbose:
            print(f"CSV报告已保存(无异常数据): {output_path}")
        return

    import csv

    with open(output_path, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow([
            "异常ID", "异常类型", "风险等级", "总金额",
            "净金额", "对冲比率", "对冲评分", "环长度", "环路径", "涉及科室"
        ])

        for a in anomalies:
            # 将环路径转换为可读字符串
            path_str = " -> ".join(a.cycle.path) if a.cycle.path else ""
            writer.writerow([
                a.anomaly_id,
                a.anomaly_type.value,
                a.anomaly_level.value,
                f"{a.gross_amount:.2f}",
                f"{a.net_amount:.2f}",
                f"{a.hedge_ratio:.4f}",
                f"{a.cycle.hedge_score:.1f}",
                a.cycle.cycle_length,
                path_str,
                "|".join(a.involved_depts)
            ])

    if verbose:
        print(f"CSV报告已保存: {output_path}")


def generate_html_report(
    cycles: list,
    anomalies: list,
    classifier,
    output_path: str,
    hospital_name: str = "某医院",
    verbose: bool = False
):
    """生成HTML可视化报告"""
    if verbose:
        print(f"正在生成HTML报告: {output_path}")

    config = ReportConfig(
        title="HIS收费幽灵对冲检测报告",
        hospital_name=hospital_name,
    )

    reporter = HTMLReporter(config)

    # 获取统计信息
    detector = CycleDetector.__new__(CycleDetector)
    detector._all_cycles = cycles

    statistics = detector.get_cycle_statistics() if hasattr(detector, 'get_cycle_statistics') else {
        "total_cycles": len(cycles),
        "hedge_cycles": len([c for c in cycles if c.cycle_type.value != "normal_flow"]),
        "total_amount": sum(c.total_amount for c in cycles),
        "avg_hedge_score": sum(c.hedge_score for c in cycles) / len(cycles) if cycles else 0,
    }

    html_content = reporter.generate_report(
        cycles=cycles,
        anomalies=anomalies,
        statistics=statistics,
        output_path=output_path
    )

    if verbose:
        print(f"HTML报告已保存: {output_path}")


def generate_llm_report(
    anomalies: list,
    classifier,
    output_path: str = None,
    verbose: bool = False
):
    """生成LLM归因分析报告（可选）"""
    if not anomalies:
        if verbose:
            print("无异常，跳过LLM报告")
        return

    # 检查是否有API密钥
    api_key = os.environ.get("OPENAI_API_KEY") or os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        if verbose:
            print("未设置API密钥，跳过LLM报告")
        return

    if verbose:
        print("正在生成LLM归因报告...")

    try:
        llm_reporter = LLMReporter()
        llm_report = llm_reporter.generate_report(classifier)

        if output_path:
            with open(output_path, 'w', encoding='utf-8') as f:
                f.write(llm_report)
            if verbose:
                print(f"LLM报告已保存: {output_path}")
        else:
            print("\n" + "=" * 60)
            print("LLM归因分析报告:")
            print("=" * 60)
            print(llm_report)
    except Exception as e:
        if verbose:
            print(f"LLM报告生成失败: {e}")


def main():
    parser = argparse.ArgumentParser(
        description="HIS收费幽灵对冲检测器 - 用图异常检测算法识别跨科室收费对冲模式",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python run.py --input data/sample/charges.csv
  python run.py --input data/sample/charges.csv --output report.html --format html
  python run.py --input data/sample/charges.csv --min-amount 500 --verbose
  python run.py --input data/sample/charges.json --format json --output result.json
        """
    )

    parser.add_argument(
        "--input", "-i",
        required=True,
        help="输入收费数据文件（CSV或JSON）"
    )

    parser.add_argument(
        "--output", "-o",
        default="./output/report.html",
        help="输出报告路径（支持.html/.json/.csv）"
    )

    parser.add_argument(
        "--format", "-f",
        choices=["html", "json", "csv", "all"],
        default="html",
        help="输出格式: html（默认）、json、csv、all"
    )

    parser.add_argument(
        "--threshold", "-t",
        type=float,
        default=1000,
        help="对冲金额阈值（默认1000）"
    )

    parser.add_argument(
        "--min-amount",
        type=float,
        default=500,
        help="最小对冲金额（默认500）"
    )

    parser.add_argument(
        "--min-cycle-length",
        type=int,
        default=3,
        help="最小环长度（默认3）"
    )

    parser.add_argument(
        "--max-length",
        type=int,
        default=8,
        help="最大环长度（默认8）"
    )

    parser.add_argument(
        "--min-score",
        type=float,
        default=30,
        help="最小对冲评分（默认30）"
    )

    parser.add_argument(
        "--min-ratio",
        type=float,
        default=0.3,
        help="最小对冲比率（默认0.3）"
    )

    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="详细输出模式"
    )

    parser.add_argument(
        "--hospital",
        default="某医院",
        help="医院名称（用于报告）"
    )

    parser.add_argument(
        "--no-llm",
        action="store_true",
        help="禁用LLM报告"
    )

    parser.add_argument(
        "--export-csv",
        action="store_true",
        help="导出CSV格式异常记录"
    )

    parser.add_argument(
        "--parallel",
        action="store_true",
        help="使用多进程并行检测（大规模图优化）"
    )

    parser.add_argument(
        "--workers",
        type=int,
        default=None,
        help="并行检测的工作进程数（默认CPU核心数）"
    )

    parser.add_argument(
        "--sampled",
        action="store_true",
        help="使用采样检测（大数据集优化）"
    )

    parser.add_argument(
        "--sample-ratio",
        type=float,
        default=0.3,
        help="采样检测的采样比例（0-1，默认0.3）"
    )

    args = parser.parse_args()

    # 阈值校验
    if args.min_amount < 0:
        raise ValueError("--min-amount must be >= 0")
    if args.min_cycle_length < 3:
        raise ValueError("--min-cycle-length must be >= 3")
    if args.max_length < args.min_cycle_length:
        raise ValueError("--max-length must be >= --min-cycle-length")
    if args.min_score < 0 or args.min_score > 100:
        raise ValueError("--min-score must be between 0 and 100")
    if args.min_ratio < 0 or args.min_ratio > 1:
        raise ValueError("--min-ratio must be between 0 and 1")

    # 确保输出目录存在
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    try:
        # 1. 加载数据
        loader, records = load_data(args.input, args.verbose)

        # 2. 构建图
        builder = build_graph(records, args.verbose)

        # 3. 检测环
        cycles, detector = detect_cycles(
            builder.get_graph(),
            max_length=args.max_length,
            min_amount=args.min_amount,
            min_score=args.min_score,
            min_cycle_length=args.min_cycle_length,
            verbose=args.verbose,
            parallel=args.parallel,
            max_workers=args.workers,
            sampled=args.sampled,
            sample_ratio=args.sample_ratio
        )

        if not cycles:
            print("\n未检测到资金流环")
            return

        # 4. 分类异常
        anomalies, classifier = classify_anomalies(
            cycles,
            min_ratio=args.min_ratio,
            min_amount=args.min_amount,
            verbose=args.verbose
        )

        # 5. 生成报告
        # --export-csv 专用标志：强制输出CSV到指定路径
        if args.export_csv:
            csv_path = str(output_path) if str(output_path).endswith(".csv") else str(output_path.with_suffix(".csv"))
            generate_csv_report(
                anomalies,
                output_path=csv_path,
                verbose=args.verbose
            )
        else:
            if args.format in ["html", "all"]:
                html_path = str(output_path) if args.format == "html" else str(output_path.with_suffix(".html"))
                generate_html_report(
                    cycles, anomalies, classifier,
                    output_path=html_path,
                    hospital_name=args.hospital,
                    verbose=args.verbose
                )

            if args.format in ["json", "all"]:
                json_path = str(output_path.with_suffix(".json"))
                generate_json_report(
                    cycles, anomalies, classifier,
                    output_path=json_path,
                    verbose=args.verbose
                )

            if args.format in ["csv", "all"]:
                csv_path = str(output_path.with_suffix(".csv"))
                generate_csv_report(
                    anomalies,
                    output_path=csv_path,
                    verbose=args.verbose
                )

        # 6. LLM报告（可选）
        if not args.no_llm and args.format == "all":
            llm_path = str(output_path.with_suffix(".md"))
            generate_llm_report(
                anomalies, classifier,
                output_path=llm_path,
                verbose=args.verbose
            )

        print("\n检测完成!")

    except Exception as e:
        print(f"\n错误: {e}")
        if args.verbose:
            import traceback
            traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()