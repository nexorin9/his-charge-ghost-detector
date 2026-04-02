"""
HTML可视化报告生成器
生成可读性高的HTML格式资金流向异常报告
"""

from typing import List, Dict, Any, Optional
from dataclasses import dataclass
from datetime import datetime
import os

from jinja2 import Environment, FileSystemLoader, Template

from .cycle_detector import Cycle, CycleType, CycleDirection
from .anomaly_classifier import Anomaly, AnomalyType, AnomalyLevel


@dataclass
class ReportConfig:
    """报告配置"""
    title: str = "HIS收费幽灵对冲检测报告"
    hospital_name: str = "某医院"
    output_dir: str = "./output"
    include_charts: bool = True
    ascii_flowchart: bool = True


class HTMLReporter:
    """HTML报告生成器"""

    # ANSI颜色对应的HTML颜色
    COLORS = {
        "reset": "#000000",
        "red": "#DC3545",
        "green": "#28A745",
        "yellow": "#FFC107",
        "blue": "#007BFF",
        "magenta": "#E83E8C",
        "cyan": "#17A2B8",
        "bold_red": "#8B0000",
        "bold_green": "#006400",
        "bold_yellow": "#B8860B",
    }

    # 异常等级颜色
    LEVEL_COLORS = {
        AnomalyLevel.CRITICAL: "#DC3545",
        AnomalyLevel.HIGH: "#FD7E14",
        AnomalyLevel.MEDIUM: "#FFC107",
        AnomalyLevel.LOW: "#17A2B8",
        AnomalyLevel.INFO: "#6C757D",
    }

    # 异常类型颜色
    TYPE_COLORS = {
        AnomalyType.COMPLETE_HEDGE: "#DC3545",
        AnomalyType.COMPLETE_HEDGE_DEPT: "#DC3545",
        AnomalyType.COMPLETE_HEDGE_ITEM: "#DC3545",
        AnomalyType.PARTIAL_HEDGE: "#FD7E14",
        AnomalyType.PARTIAL_HEDGE_HIGH: "#FD7E14",
        AnomalyType.PARTIAL_HEDGE_CROSS: "#FD7E14",
        AnomalyType.SUSPECTED_HEDGE: "#FFC107",
        AnomalyType.SUSPECTED_HEDGE_WEAK: "#6C757D",
        AnomalyType.NORMAL: "#28A745",
        AnomalyType.NORMAL_SIMPLE: "#28A745",
    }

    def __init__(
        self,
        config: Optional[ReportConfig] = None,
        template_dir: Optional[str] = None
    ):
        self.config = config or ReportConfig()
        self.template_dir = template_dir

        # 如果没有指定模板目录，使用内置模板
        if not template_dir:
            self._create_default_template()

    def _create_default_template(self):
        """创建默认模板"""
        template_str = self._get_default_template()
        self.env = Environment(loader=FileSystemLoader(["."]))
        self.env.filters['ansi_to_html'] = self._ansi_to_html_filter
        self.env.filters['level_color'] = self._level_color_filter
        self.env.filters['type_color'] = self._type_color_filter
        self.template = self.env.from_string(template_str)
        self.template_dir = "."  # Dummy for reference

    def _ansi_to_html_filter(self, text: str) -> str:
        """ANSI转HTML过滤器"""
        if not text:
            return ""
        result = text
        replacements = {
            "\033[91m": '<span style="color:#DC3545">',
            "\033[92m": '<span style="color:#28A745">',
            "\033[93m": '<span style="color:#FFC107">',
            "\033[94m": '<span style="color:#007BFF">',
            "\033[95m": '<span style="color:#E83E8C">',
            "\033[96m": '<span style="color:#17A2B8">',
            "\033[01m": '<span style="font-weight:bold">',
            "\033[0m": "</span>",
        }
        for ansi, html in replacements.items():
            result = result.replace(ansi, html)
        # 清理未匹配的\033[*
        import re
        result = re.sub(r'\033\[[0-9;]*m', '', result)
        return result

    def _level_color_filter(self, level: str) -> str:
        """异常等级颜色过滤器"""
        level_map = {
            "critical": "#DC3545",
            "high": "#FD7E14",
            "medium": "#FFC107",
            "low": "#17A2B8",
            "info": "#6C757D",
        }
        return level_map.get(level, "#6C757D")

    def _type_color_filter(self, type_name: str) -> str:
        """异常类型颜色过滤器"""
        type_map = {
            "complete_hedge": "#DC3545",
            "complete_hedge_dept": "#DC3545",
            "complete_hedge_item": "#DC3545",
            "partial_hedge": "#FD7E14",
            "partial_hedge_high": "#FD7E14",
            "partial_hedge_cross": "#FD7E14",
            "suspected_hedge": "#FFC107",
            "suspected_hedge_weak": "#6C757D",
            "normal": "#28A745",
            "normal_simple": "#28A745",
        }
        return type_map.get(type_name, "#6C757D")

    def generate_ascii_flowchart(self, cycle: Cycle) -> str:
        """生成资金流向ASCII图表"""
        if not cycle.edges:
            return "无资金流向数据"

        lines = []
        lines.append("=" * 60)
        lines.append(f" 环ID: {cycle.cycle_id}  |  对冲评分: {cycle.hedge_score:.1f}  |  环长度: {cycle.cycle_length}")
        lines.append("=" * 60)

        # 生成节点信息映射
        node_labels = {}
        for i, node in enumerate(cycle.path[:-1]):
            node_labels[node] = f"[{i+1}]"

        # 绘制流向
        for i, edge in enumerate(cycle.edges):
            source = edge.source
            target = edge.target
            source_label = node_labels.get(source, source[:8])
            target_label = node_labels.get(target, target[:8])

            # 简化显示
            src_short = source.replace("dept_", "科:").replace("item_", "项:")
            tgt_short = target.replace("dept_", "科:").replace("item_", "项:")

            arrow = ">>>" if edge.weight > 0 else "<<<"
            lines.append(
                f"  {src_short:<20} {arrow} [{edge.weight:>10.2f}] >>> {tgt_short}"
            )

        # 汇总信息
        lines.append("-" * 60)
        lines.append(
            f"  流入: {cycle.inflow_amount:>10.2f}  |  "
            f"流出: {cycle.outflow_amount:>10.2f}  |  "
            f"净: {cycle.net_amount:>10.2f}"
        )
        lines.append(
            f"  对冲比率: {cycle.hedge_ratio:.2%}  |  类型: {cycle.cycle_type.value}"
        )
        lines.append("=" * 60)

        return "\n".join(lines)

    def generate_summary_table(self, anomalies: List[Anomaly]) -> List[Dict[str, Any]]:
        """生成异常汇总表格数据"""
        table_data = []
        for anomaly in anomalies:
            level_str = anomaly.anomaly_level.value.upper()
            type_str = anomaly.anomaly_type.value.replace("_", " ")

            row = {
                "id": anomaly.anomaly_id,
                "level": level_str,
                "level_color": self.LEVEL_COLORS.get(anomaly.anomaly_level, "#6C757D"),
                "type": type_str,
                "type_color": self.TYPE_COLORS.get(anomaly.anomaly_type, "#6C757D"),
                "gross_amount": f"{anomaly.gross_amount:,.2f}",
                "net_amount": f"{anomaly.net_amount:,.2f}",
                "hedge_ratio": f"{anomaly.hedge_ratio:.1%}",
                "depts": ", ".join(anomaly.involved_depts[:3]),
                "score": f"{anomaly.cycle.hedge_score:.1f}",
            }
            table_data.append(row)
        return table_data

    def generate_flow_diagram_html(self, cycle: Cycle) -> str:
        """生成资金流向HTML图表"""
        # 生成简化的节点列表
        nodes_html = []
        edges_html = []

        for i, node in enumerate(cycle.path[:-1]):
            node_id = f"node_{i}"
            label = node.replace("dept_", "科:").replace("item_", "项:")
            node_type = "dept" if node.startswith("dept_") else "item"

            # 确定节点颜色
            bg_color = "#E3F2FD" if node_type == "dept" else "#FFF3E0"
            border_color = "#007BFF" if node_type == "dept" else "#FF9800"

            nodes_html.append(f'''
            <div id="{node_id}" class="flow-node {node_type}"
                 style="background:{bg_color}; border-color:{border_color}">
                <div class="node-label">{label}</div>
            </div>''')

        # 生成边
        for i, edge in enumerate(cycle.edges):
            source_idx = i
            target_idx = (i + 1) % len(cycle.edges)

            edges_html.append(f'''
            <div class="flow-edge" data-source="{source_idx}" data-target="{target_idx}">
                <span class="edge-weight">{edge.weight:.2f}</span>
            </div>''')

        return "\n".join(nodes_html) + "\n".join(edges_html)

    def generate_report(
        self,
        cycles: List[Cycle],
        anomalies: List[Anomaly],
        statistics: Dict[str, Any],
        output_path: Optional[str] = None
    ) -> str:
        """
        生成完整的HTML报告

        Args:
            cycles: 环检测结果
            anomalies: 异常分类结果
            statistics: 统计信息
            output_path: 输出文件路径

        Returns:
            HTML报告内容
        """
        # 准备报告数据
        report_data = {
            "title": self.config.title,
            "hospital_name": self.config.hospital_name,
            "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "statistics": statistics,
            "anomaly_summary": self._get_anomaly_summary(anomalies),
            "table_data": self.generate_summary_table(anomalies),
            "cycles_detail": [self._prepare_cycle_detail(c) for c in cycles[:20]],  # 最多20个
            "config": self.config,
        }

        # 渲染模板
        html_content = self.template.render(**report_data)

        # 如果指定了输出路径，写入文件
        if output_path:
            os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
            with open(output_path, "w", encoding="utf-8") as f:
                f.write(html_content)

        return html_content

    def _get_anomaly_summary(self, anomalies: List[Anomaly]) -> Dict[str, Any]:
        """获取异常汇总信息"""
        if not anomalies:
            return {
                "total": 0,
                "critical": 0,
                "high": 0,
                "medium": 0,
                "low": 0,
                "total_amount": 0,
            }

        from collections import Counter
        levels = Counter(a.anomaly_level for a in anomalies)

        return {
            "total": len(anomalies),
            "critical": levels.get(AnomalyLevel.CRITICAL, 0),
            "high": levels.get(AnomalyLevel.HIGH, 0),
            "medium": levels.get(AnomalyLevel.MEDIUM, 0),
            "low": levels.get(AnomalyLevel.LOW, 0),
            "total_amount": sum(a.gross_amount for a in anomalies),
        }

    def _prepare_cycle_detail(self, cycle: Cycle) -> Dict[str, Any]:
        """准备环详细信息"""
        return {
            "cycle_id": cycle.cycle_id,
            "hedge_score": cycle.hedge_score,
            "cycle_type": cycle.cycle_type.value,
            "cycle_type_display": cycle.cycle_type.value.replace("_", " ").title(),
            "cycle_length": cycle.cycle_length,
            "total_amount": cycle.total_amount,
            "inflow_amount": cycle.inflow_amount,
            "outflow_amount": cycle.outflow_amount,
            "net_amount": cycle.net_amount,
            "hedge_ratio": cycle.hedge_ratio,
            "dept_nodes": cycle.dept_nodes,
            "charge_item_nodes": cycle.charge_item_nodes,
            "path_display": " → ".join(cycle.path),
            "ascii_flow": self.generate_ascii_flowchart(cycle),
            "direction": cycle.direction.value,
        }

    @staticmethod
    def _get_default_template() -> str:
        """获取默认HTML模板"""
        return """<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{{ title }}</title>
    <style>
        * {
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }
        :root {
            --primary: #1a237e;
            --primary-light: #3949ab;
            --secondary: #0d47a1;
            --critical: #c62828;
            --critical-bg: #ffebee;
            --high: #e65100;
            --high-bg: #fff3e0;
            --medium: #f9a825;
            --medium-bg: #fffde7;
            --low: #00838f;
            --low-bg: #e0f7fa;
            --success: #2e7d32;
            --success-bg: #e8f5e9;
            --bg: #f5f7fa;
            --card-bg: #ffffff;
            --text: #212121;
            --text-secondary: #757575;
            --border: #e0e0e0;
            --dept-color: #1976d2;
            --item-color: #f57c00;
        }
        body {
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
            background: var(--bg);
            color: var(--text);
            line-height: 1.6;
        }
        .container {
            max-width: 1400px;
            margin: 0 auto;
            padding: 24px;
        }
        .header {
            background: linear-gradient(135deg, var(--primary) 0%, var(--secondary) 100%);
            color: white;
            padding: 32px;
            border-radius: 16px;
            margin-bottom: 24px;
            box-shadow: 0 8px 32px rgba(26, 35, 126, 0.3);
            position: relative;
            overflow: hidden;
        }
        .header::before {
            content: '';
            position: absolute;
            top: -50%;
            right: -10%;
            width: 300px;
            height: 300px;
            background: rgba(255,255,255,0.1);
            border-radius: 50%;
        }
        .header h1 {
            font-size: 32px;
            margin-bottom: 12px;
            font-weight: 600;
            position: relative;
        }
        .header .meta {
            font-size: 14px;
            opacity: 0.95;
            display: flex;
            gap: 24px;
            position: relative;
        }
        .card {
            background: var(--card-bg);
            border-radius: 16px;
            padding: 24px;
            margin-bottom: 24px;
            box-shadow: 0 4px 16px rgba(0,0,0,0.08);
            transition: transform 0.2s, box-shadow 0.2s;
        }
        .card:hover {
            box-shadow: 0 6px 24px rgba(0,0,0,0.12);
        }
        .card h2 {
            color: var(--primary);
            border-bottom: 3px solid var(--primary);
            padding-bottom: 12px;
            margin-bottom: 20px;
            font-size: 20px;
            display: flex;
            align-items: center;
            gap: 10px;
        }
        .card h2::before {
            content: '';
            width: 4px;
            height: 20px;
            background: var(--primary);
            border-radius: 2px;
        }
        .summary-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(160px, 1fr));
            gap: 16px;
        }
        .summary-item {
            background: linear-gradient(135deg, #f8f9fa 0%, #e8eaf6 100%);
            padding: 20px 16px;
            border-radius: 12px;
            text-align: center;
            transition: transform 0.2s;
            border: 1px solid var(--border);
        }
        .summary-item:hover {
            transform: translateY(-2px);
        }
        .summary-item.critical {
            background: linear-gradient(135deg, var(--critical-bg) 0%, #ffcdd2 100%);
            border-color: var(--critical);
        }
        .summary-item.high {
            background: linear-gradient(135deg, var(--high-bg) 0%, #ffe0b2 100%);
            border-color: var(--high);
        }
        .summary-item.medium {
            background: linear-gradient(135deg, var(--medium-bg) 0%, #fff9c4 100%);
            border-color: var(--medium);
        }
        .summary-item.low {
            background: linear-gradient(135deg, var(--low-bg) 0%, #b2ebf2 100%);
            border-color: var(--low);
        }
        .summary-item .value {
            font-size: 36px;
            font-weight: bold;
            color: var(--primary);
            line-height: 1.2;
        }
        .summary-item.critical .value { color: var(--critical); }
        .summary-item.high .value { color: var(--high); }
        .summary-item .label {
            font-size: 13px;
            color: var(--text-secondary);
            text-transform: uppercase;
            letter-spacing: 0.5px;
            margin-top: 4px;
        }
        .table-wrapper {
            overflow-x: auto;
            border-radius: 12px;
            border: 1px solid var(--border);
        }
        table {
            width: 100%;
            border-collapse: collapse;
            font-size: 14px;
        }
        th {
            background: linear-gradient(135deg, var(--primary) 0%, var(--primary-light) 100%);
            color: white;
            padding: 14px 12px;
            text-align: left;
            font-weight: 600;
            cursor: pointer;
            user-select: none;
            position: relative;
            transition: background 0.2s;
        }
        th:hover {
            background: linear-gradient(135deg, var(--primary-light) 0%, var(--primary) 100%);
        }
        th::after {
            content: '⇅';
            position: absolute;
            right: 8px;
            opacity: 0.5;
            font-size: 12px;
        }
        th.sort-asc::after { content: '↑'; opacity: 1; }
        th.sort-desc::after { content: '↓'; opacity: 1; }
        td {
            padding: 12px;
            border-bottom: 1px solid var(--border);
            transition: background 0.2s;
        }
        tr {
            transition: background 0.2s;
        }
        tbody tr:hover {
            background: #f8f9fa;
        }
        tbody tr:nth-child(even) {
            background: #fafafa;
        }
        tbody tr:nth-child(even):hover {
            background: #f0f0f0;
        }
        .badge {
            display: inline-block;
            padding: 5px 10px;
            border-radius: 20px;
            font-size: 11px;
            font-weight: bold;
            color: white;
            text-transform: uppercase;
            letter-spacing: 0.5px;
        }
        .badge-critical { background: var(--critical); }
        .badge-high { background: var(--high); }
        .badge-medium { background: var(--medium); color: #333; }
        .badge-low { background: var(--low); }
        .badge-info { background: var(--text-secondary); }
        .amount {
            font-family: "Consolas", "Monaco", monospace;
            text-align: right;
            font-weight: 500;
        }
        .cycle-detail {
            background: linear-gradient(135deg, #f8f9fa 0%, #e8eaf6 100%);
            border-left: 5px solid var(--primary);
            padding: 20px;
            margin: 16px 0;
            border-radius: 0 12px 12px 0;
            transition: border-color 0.2s;
        }
        .cycle-detail:hover {
            border-left-color: var(--secondary);
        }
        .cycle-header {
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 12px;
            flex-wrap: wrap;
            gap: 10px;
        }
        .cycle-id {
            font-weight: bold;
            color: var(--primary);
            font-size: 16px;
        }
        .cycle-score {
            background: linear-gradient(135deg, var(--primary) 0%, var(--secondary) 100%);
            color: white;
            padding: 6px 16px;
            border-radius: 20px;
            font-weight: bold;
            font-size: 14px;
        }
        .cycle-meta {
            display: flex;
            gap: 20px;
            margin-bottom: 12px;
            flex-wrap: wrap;
            font-size: 14px;
            color: var(--text-secondary);
        }
        .cycle-meta strong {
            color: var(--text);
        }
        .ascii-flow {
            background: linear-gradient(135deg, #263238 0%, #37474f 100%);
            color: #aed581;
            padding: 16px 20px;
            border-radius: 12px;
            font-family: "Consolas", "Monaco", monospace;
            font-size: 13px;
            overflow-x: auto;
            white-space: pre;
            margin: 12px 0;
            box-shadow: inset 0 2px 8px rgba(0,0,0,0.3);
        }
        .metrics {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(120px, 1fr));
            gap: 12px;
            margin-top: 12px;
        }
        .metric {
            background: white;
            padding: 12px;
            border-radius: 8px;
            text-align: center;
            box-shadow: 0 2px 8px rgba(0,0,0,0.06);
        }
        .metric .value {
            font-size: 20px;
            font-weight: bold;
            color: var(--primary);
        }
        .metric .label {
            font-size: 12px;
            color: var(--text-secondary);
            margin-top: 2px;
        }
        .empty-state {
            text-align: center;
            padding: 48px;
            color: var(--text-secondary);
        }
        .empty-state .icon {
            font-size: 56px;
            margin-bottom: 16px;
        }
        .empty-state.success .icon { color: var(--success); }
        .empty-state.warning .icon { color: var(--medium); }
        .footer {
            text-align: center;
            padding: 24px;
            color: var(--text-secondary);
            font-size: 13px;
        }
        .footer a {
            color: var(--primary);
            text-decoration: none;
        }

        /* 资金流向可视化 */
        .flow-visualization {
            margin: 16px 0;
            background: white;
            border-radius: 12px;
            padding: 20px;
            box-shadow: 0 2px 12px rgba(0,0,0,0.06);
        }
        .flow-chart {
            display: flex;
            align-items: center;
            justify-content: flex-start;
            overflow-x: auto;
            padding: 20px 0;
            gap: 0;
        }
        .flow-node {
            display: flex;
            flex-direction: column;
            align-items: center;
            min-width: 100px;
        }
        .flow-node-box {
            padding: 12px 16px;
            border-radius: 10px;
            font-weight: 600;
            font-size: 13px;
            text-align: center;
            box-shadow: 0 3px 12px rgba(0,0,0,0.15);
            transition: transform 0.2s, box-shadow 0.2s;
            max-width: 120px;
            word-break: break-word;
        }
        .flow-node-box:hover {
            transform: scale(1.05);
            box-shadow: 0 6px 20px rgba(0,0,0,0.2);
        }
        .flow-node.dept .flow-node-box {
            background: linear-gradient(135deg, var(--dept-color) 0%, #1565c0 100%);
            color: white;
            border: 2px solid var(--dept-color);
        }
        .flow-node.item .flow-node-box {
            background: linear-gradient(135deg, var(--item-color) 0%, #ef6c00 100%);
            color: white;
            border: 2px solid var(--item-color);
        }
        .flow-node-type {
            font-size: 10px;
            color: var(--text-secondary);
            margin-top: 6px;
            text-transform: uppercase;
        }
        .flow-arrow {
            display: flex;
            flex-direction: column;
            align-items: center;
            padding: 0 8px;
            min-width: 60px;
        }
        .flow-arrow-line {
            width: 60px;
            height: 3px;
            background: linear-gradient(90deg, var(--primary) 0%, var(--secondary) 100%);
            position: relative;
        }
        .flow-arrow-line::before,
        .flow-arrow-line::after {
            content: '';
            position: absolute;
            border: 6px solid transparent;
        }
        .flow-arrow-line::before {
            right: 0;
            border-left-color: var(--secondary);
            top: -6px;
        }
        .flow-arrow-line::after {
            right: 0;
            border-left-color: var(--secondary);
            bottom: -6px;
        }
        .flow-arrow-line.top::before { top: auto; bottom: -6px; }
        .flow-arrow-line.top::after { display: none; }
        .flow-arrow-amount {
            font-size: 12px;
            font-weight: bold;
            color: var(--primary);
            margin-top: 4px;
            font-family: "Consolas", monospace;
        }
        .flow-summary {
            display: flex;
            justify-content: space-around;
            margin-top: 16px;
            padding-top: 16px;
            border-top: 1px solid var(--border);
        }
        .flow-summary-item {
            text-align: center;
        }
        .flow-summary-item .value {
            font-size: 18px;
            font-weight: bold;
            color: var(--primary);
        }
        .flow-summary-item .label {
            font-size: 12px;
            color: var(--text-secondary);
        }

        /* Tab navigation */
        .tabs {
            display: flex;
            gap: 4px;
            margin-bottom: 16px;
            background: #f0f0f0;
            padding: 4px;
            border-radius: 12px;
        }
        .tab {
            flex: 1;
            padding: 10px 20px;
            border: none;
            background: transparent;
            cursor: pointer;
            border-radius: 8px;
            font-size: 14px;
            font-weight: 500;
            color: var(--text-secondary);
            transition: all 0.2s;
        }
        .tab:hover {
            background: white;
            color: var(--text);
        }
        .tab.active {
            background: var(--primary);
            color: white;
            box-shadow: 0 2px 8px rgba(26, 35, 126, 0.3);
        }
        .tab-content {
            display: none;
        }
        .tab-content.active {
            display: block;
        }

        @media (max-width: 768px) {
            .container { padding: 16px; }
            .header { padding: 24px; }
            .header h1 { font-size: 24px; }
            .summary-grid { grid-template-columns: repeat(2, 1fr); }
            .metrics { grid-template-columns: repeat(2, 1fr); }
            .flow-chart { flex-wrap: wrap; }
        }
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>{{ title }}</h1>
            <div class="meta">
                <div>医院: {{ hospital_name }}</div>
                <div>生成时间: {{ generated_at }}</div>
            </div>
        </div>

        <!-- 异常汇总 -->
        <div class="card">
            <h2>异常汇总</h2>
            <div class="summary-grid">
                <div class="summary-item">
                    <div class="value">{{ anomaly_summary.total }}</div>
                    <div class="label">总异常数</div>
                </div>
                <div class="summary-item critical">
                    <div class="value">{{ anomaly_summary.critical }}</div>
                    <div class="label">极高风险</div>
                </div>
                <div class="summary-item high">
                    <div class="value">{{ anomaly_summary.high }}</div>
                    <div class="label">高风险</div>
                </div>
                <div class="summary-item medium">
                    <div class="value">{{ anomaly_summary.medium }}</div>
                    <div class="label">中等风险</div>
                </div>
                <div class="summary-item low">
                    <div class="value">{{ anomaly_summary.low }}</div>
                    <div class="label">低风险</div>
                </div>
                <div class="summary-item">
                    <div class="value">{{ "%.2f"|format(anomaly_summary.total_amount) }}</div>
                    <div class="label">总金额</div>
                </div>
            </div>
        </div>

        <!-- 统计信息 -->
        {% if statistics %}
        <div class="card">
            <h2>检测统计</h2>
            <div class="metrics">
                <div class="metric">
                    <div class="value">{{ statistics.total_cycles }}</div>
                    <div class="label">检测环总数</div>
                </div>
                <div class="metric">
                    <div class="value">{{ statistics.hedge_cycles }}</div>
                    <div class="label">对冲环数</div>
                </div>
                <div class="metric">
                    <div class="value">{{ "%.2f"|format(statistics.total_amount) }}</div>
                    <div class="label">环内总金额</div>
                </div>
                <div class="metric">
                    <div class="value">{{ "%.1f"|format(statistics.avg_hedge_score) }}</div>
                    <div class="label">平均对冲评分</div>
                </div>
            </div>
        </div>
        {% endif %}

        <!-- 异常列表 -->
        <div class="card">
            <h2>异常详情列表</h2>
            {% if table_data %}
            <div class="tabs">
                <button class="tab active" onclick="showTab('table-view')">表格视图</button>
                <button class="tab" onclick="showTab('cards-view')">卡片视图</button>
            </div>
            <div id="table-view" class="tab-content active">
                <div class="table-wrapper">
                    <table id="anomaly-table">
                        <thead>
                            <tr>
                                <th data-sort="id">ID</th>
                                <th data-sort="level">风险等级</th>
                                <th data-sort="type">异常类型</th>
                                <th data-sort="gross">总金额</th>
                                <th data-sort="net">净金额</th>
                                <th data-sort="ratio">对冲比率</th>
                                <th data-sort="score">对冲评分</th>
                                <th>涉及科室</th>
                            </tr>
                        </thead>
                        <tbody>
                            {% for row in table_data %}
                            <tr>
                                <td>{{ row.id }}</td>
                                <td>
                                    <span class="badge badge-{{ row.level.lower() }}">
                                        {{ row.level }}
                                    </span>
                                </td>
                                <td>{{ row.type }}</td>
                                <td class="amount" data-value="{{ row.gross_amount.replace(',', '') }}">{{ row.gross_amount }}</td>
                                <td class="amount" data-value="{{ row.net_amount.replace(',', '') }}">{{ row.net_amount }}</td>
                                <td data-value="{{ row.hedge_ratio.replace('%', '') }}">{{ row.hedge_ratio }}</td>
                                <td data-value="{{ row.score }}">{{ row.score }}</td>
                                <td>{{ row.depts }}</td>
                            </tr>
                            {% endfor %}
                        </tbody>
                    </table>
                </div>
            </div>
            <div id="cards-view" class="tab-content">
                <div style="display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 16px;">
                    {% for row in table_data %}
                    <div style="background: linear-gradient(135deg, #f8f9fa 0%, #e8eaf6 100%); border-radius: 12px; padding: 16px; border-left: 4px solid {{ row.level_color }};">
                        <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px;">
                            <strong style="color: var(--primary);">{{ row.id }}</strong>
                            <span class="badge badge-{{ row.level.lower() }}">{{ row.level }}</span>
                        </div>
                        <div style="font-size: 13px; color: var(--text-secondary); margin-bottom: 8px;">
                            <strong>类型:</strong> {{ row.type }}
                        </div>
                        <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 8px; font-size: 13px;">
                            <div><strong>总金额:</strong> <span class="amount">{{ row.gross_amount }}</span></div>
                            <div><strong>净金额:</strong> <span class="amount">{{ row.net_amount }}</span></div>
                            <div><strong>对冲比率:</strong> {{ row.hedge_ratio }}</div>
                            <div><strong>评分:</strong> {{ row.score }}</div>
                        </div>
                        <div style="margin-top: 8px; font-size: 12px; color: var(--text-secondary);">
                            <strong>科室:</strong> {{ row.depts }}
                        </div>
                    </div>
                    {% endfor %}
                </div>
            </div>
            {% else %}
            <div class="empty-state success">
                <div class="icon">✓</div>
                <div>未检测到异常</div>
            </div>
            {% endif %}
        </div>

        <!-- 环详情 -->
        <div class="card">
            <h2>资金流向环详情</h2>
            {% if cycles_detail %}
                {% for cycle in cycles_detail %}
                <div class="cycle-detail">
                    <div class="cycle-header">
                        <span class="cycle-id">{{ cycle.cycle_id }}</span>
                        <span class="cycle-score">评分: {{ "%.1f"|format(cycle.hedge_score) }}</span>
                    </div>
                    <div class="cycle-meta">
                        <span><strong>类型:</strong> {{ cycle.cycle_type_display }}</span>
                        <span><strong>长度:</strong> {{ cycle.cycle_length }}</span>
                        <span><strong>方向:</strong> {{ cycle.direction }}</span>
                    </div>

                    <!-- 资金流向可视化图表 -->
                    <div class="flow-visualization">
                        <div class="flow-chart" id="flow-chart-{{ cycle.cycle_id }}">
                            <!-- JS will render this -->
                        </div>
                        <div class="flow-summary">
                            <div class="flow-summary-item">
                                <div class="value">{{ "%.2f"|format(cycle.total_amount) }}</div>
                                <div class="label">总金额</div>
                            </div>
                            <div class="flow-summary-item">
                                <div class="value">{{ "%.2f"|format(cycle.inflow_amount) }}</div>
                                <div class="label">流入</div>
                            </div>
                            <div class="flow-summary-item">
                                <div class="value">{{ "%.2f"|format(cycle.outflow_amount) }}</div>
                                <div class="label">流出</div>
                            </div>
                            <div class="flow-summary-item">
                                <div class="value">{{ "%.1f"|format(cycle.hedge_ratio * 100) }}%</div>
                                <div class="label">对冲比率</div>
                            </div>
                        </div>
                    </div>

                    <div class="ascii-flow">{{ cycle.ascii_flow }}</div>
                </div>
                {% endfor %}
            {% else %}
            <div class="empty-state warning">
                <div class="icon">○</div>
                <div>未检测到资金流向环</div>
            </div>
            {% endif %}
        </div>

        <div class="footer">
            本报告由 <a href="#">HIS收费幽灵对冲检测器</a> 自动生成<br>
            仅供内部审计和风险管理使用
        </div>
    </div>

    <script>
        // Table sorting functionality
        document.querySelectorAll('#anomaly-table th[data-sort]').forEach(header => {
            header.addEventListener('click', () => {
                const table = header.closest('table');
                const tbody = table.querySelector('tbody');
                const rows = Array.from(tbody.querySelectorAll('tr'));
                const column = header.dataset.sort;
                const isAsc = header.classList.contains('sort-asc');

                // Remove sort classes from all headers
                table.querySelectorAll('th').forEach(th => {
                    th.classList.remove('sort-asc', 'sort-desc');
                });

                // Add new sort class
                header.classList.add(isAsc ? 'sort-desc' : 'sort-asc');

                // Sort rows
                rows.sort((a, b) => {
                    let aVal, bVal;
                    switch(column) {
                        case 'id': aVal = a.cells[0].textContent; bVal = b.cells[0].textContent; break;
                        case 'level':
                            const levelOrder = {'CRITICAL': 0, 'HIGH': 1, 'MEDIUM': 2, 'LOW': 3, 'INFO': 4};
                            aVal = levelOrder[a.cells[1].textContent.trim()] ?? 5;
                            bVal = levelOrder[b.cells[1].textContent.trim()] ?? 5;
                            break;
                        case 'type': aVal = a.cells[2].textContent; bVal = b.cells[2].textContent; break;
                        case 'gross': aVal = parseFloat(a.cells[3].dataset.value || a.cells[3].textContent.replace(',','')); bVal = parseFloat(b.cells[3].dataset.value || b.cells[3].textContent.replace(',','')); break;
                        case 'net': aVal = parseFloat(a.cells[4].dataset.value || a.cells[4].textContent.replace(',','')); bVal = parseFloat(b.cells[4].dataset.value || b.cells[4].textContent.replace(',','')); break;
                        case 'ratio': aVal = parseFloat(a.cells[5].dataset.value || a.cells[5].textContent.replace('%','')); bVal = parseFloat(b.cells[5].dataset.value || b.cells[5].textContent.replace('%','')); break;
                        case 'score': aVal = parseFloat(a.cells[6].dataset.value || a.cells[6].textContent); bVal = parseFloat(b.cells[6].dataset.value || b.cells[6].textContent); break;
                        default: return 0;
                    }
                    if (typeof aVal === 'string') {
                        return isAsc ? bVal.localeCompare(aVal) : aVal.localeCompare(bVal);
                    }
                    return isAsc ? bVal - aVal : aVal - bVal;
                });

                // Re-append sorted rows
                rows.forEach(row => tbody.appendChild(row));
            });
        });

        // Tab functionality
        function showTab(tabId) {
            document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
            document.querySelectorAll('.tab-content').forEach(c => c.classList.remove('active'));
            document.getElementById(tabId).classList.add('active');
            event.target.classList.add('active');
        }

        // Flow chart rendering
        function renderFlowCharts() {
            document.querySelectorAll('.cycle-detail').forEach(cycleDetail => {
                const header = cycleDetail.querySelector('.cycle-id');
                if (!header) return;
                const cycleId = header.textContent;
                const chartDiv = document.getElementById('flow-chart-' + cycleId);
                if (!chartDiv || chartDiv.children.length > 0) return;

                const asciiFlow = cycleDetail.querySelector('.ascii-flow');
                if (!asciiFlow) return;

                // Parse the ASCII flow to extract node and edge info
                const lines = asciiFlow.textContent.split('\\n');
                const nodes = [];
                const edges = [];

                lines.forEach(line => {
                    const arrowMatch = line.match(/([科项]:[^\\s]+)\\s*(?:>>>|<<<)\\s*\\[\\s*([\\d.]+)\\]/);
                    if (arrowMatch) {
                        const source = arrowMatch[1].trim();
                        const amount = parseFloat(arrowMatch[2]);
                        const isForward = line.includes('>>>');
                        if (nodes.indexOf(source) === -1) {
                            nodes.push(source);
                        }
                        edges.push({ source, amount, isForward });
                    }
                });

                // If we couldn't parse, just use a simple rendering
                if (nodes.length === 0) {
                    const text = asciiFlow.textContent;
                    const matches = text.match(/[科项]:[\\S]+/g) || [];
                    matches.forEach(m => {
                        if (nodes.indexOf(m) === -1) nodes.push(m);
                    });
                }

                // Render flow chart
                nodes.forEach((node, i) => {
                    const isDept = node.startsWith('科:');
                    const nodeType = isDept ? 'dept' : 'item';
                    const nodeLabel = node.replace('科:', '').replace('项:', '');
                    const label = nodeType === 'dept' ? '科:' + nodeLabel : '项:' + nodeLabel;

                    const nodeDiv = document.createElement('div');
                    nodeDiv.className = 'flow-node ' + nodeType;
                    nodeDiv.innerHTML = '<div class="flow-node-box">' + label + '</div><div class="flow-node-type">' + (isDept ? '科室' : '收费项') + '</div>';
                    chartDiv.appendChild(nodeDiv);

                    if (i < edges.length) {
                        const edge = edges[i];
                        const arrowDiv = document.createElement('div');
                        arrowDiv.className = 'flow-arrow';
                        const dirClass = edge.isForward ? '' : 'top';
                        arrowDiv.innerHTML = '<div class="flow-arrow-line ' + dirClass + '"></div><div class="flow-arrow-amount">' + edge.amount.toFixed(2) + '</div>';
                        chartDiv.appendChild(arrowDiv);
                    }
                });
            });
        }

        // Render flow charts on load
        document.addEventListener('DOMContentLoaded', renderFlowCharts);
    </script>
</body>
</html>"""


def generate_html_report(
    cycles: List[Cycle],
    anomalies: List[Anomaly],
    statistics: Dict[str, Any],
    output_path: str,
    config: Optional[ReportConfig] = None
) -> str:
    """
    便捷函数：生成HTML报告

    Args:
        cycles: 环检测结果
        anomalies: 异常分类结果
        statistics: 统计信息
        output_path: 输出文件路径
        config: 报告配置

    Returns:
        HTML报告内容
    """
    reporter = HTMLReporter(config)
    return reporter.generate_report(cycles, anomalies, statistics, output_path)


if __name__ == "__main__":
    import json
    import argparse

    parser = argparse.ArgumentParser(description="生成HTML异常报告")
    parser.add_argument("--cycles", required=True, help="环检测结果文件（JSON）")
    parser.add_argument("--anomalies", required=True, help="异常分类结果文件（JSON）")
    parser.add_argument("--output", required=True, help="输出HTML文件路径")
    parser.add_argument("--title", default="HIS收费幽灵对冲检测报告", help="报告标题")

    args = parser.parse_args()

    # 加载数据
    with open(args.cycles, 'r', encoding='utf-8') as f:
        cycles_data = json.load(f)

    with open(args.anomalies, 'r', encoding='utf-8') as f:
        anomalies_data = json.load(f)

    # 使用便捷函数生成报告
    generate_html_report(
        cycles=cycles_data.get("cycles", []),
        anomalies=anomalies_data.get("anomalies", []),
        statistics=cycles_data.get("statistics", {}),
        output_path=args.output,
        config=ReportConfig(title=args.title)
    )

    print(f"报告已生成: {args.output}")