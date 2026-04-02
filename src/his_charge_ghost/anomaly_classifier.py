"""
幽灵对冲异常分类器
对检测到的资金流环进行异常分类，识别收费幽灵对冲模式
"""

from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass, field
from enum import Enum
from collections import defaultdict

from .cycle_detector import Cycle, CycleType, CycleDetector
from .graph_builder import BipartiteGraph


class AnomalyType(Enum):
    """异常类型枚举"""
    # 完全对冲（最严重）
    COMPLETE_HEDGE = "complete_hedge"           # 金额几乎完全对冲，嫌疑最大
    COMPLETE_HEDGE_DEPT = "complete_hedge_dept"  # 完全对冲且跨科室
    COMPLETE_HEDGE_ITEM = "complete_hedge_item"  # 完全对冲且跨收费项目

    # 部分对冲（中等嫌疑）
    PARTIAL_HEDGE = "partial_hedge"             # 金额部分重叠
    PARTIAL_HEDGE_HIGH = "partial_hedge_high"    # 部分对冲且金额较大
    PARTIAL_HEDGE_CROSS = "partial_hedge_cross"  # 部分对冲且多科室参与

    # 疑似对冲（低嫌疑）
    SUSPECTED_HEDGE = "suspected_hedge"         # 存在对冲可能但不确定
    SUSPECTED_HEDGE_WEAK = "suspected_hedge_weak" # 疑似但证据较弱

    # 正常模式
    NORMAL = "normal"                           # 非异常
    NORMAL_SIMPLE = "normal_simple"              # 简单资金流，无环


class AnomalyLevel(Enum):
    """异常等级枚举"""
    CRITICAL = "critical"    # 极高风险，需立即核查
    HIGH = "high"            # 高风险，建议优先核查
    MEDIUM = "medium"       # 中等风险，可安排例行核查
    LOW = "low"              # 低风险，可忽略或观察
    INFO = "info"            # 信息提示


@dataclass
class AnomalyThresholds:
    """异常检测阈值配置"""
    # 对冲比率阈值
    complete_hedge_ratio: float = 0.9      # 完全对冲比率下限
    partial_hedge_ratio: float = 0.6        # 部分对冲比率下限
    suspected_hedge_ratio: float = 0.3     # 疑似对冲比率下限

    # 金额阈值
    min_anomaly_amount: float = 100.0       # 最小异常金额
    high_amount_threshold: float = 5000.0  # 高金额阈值
    critical_amount_threshold: float = 20000.0  # 极高金额阈值

    # 评分阈值
    min_critical_score: float = 70.0       # 极高风险评分下限
    min_high_score: float = 50.0           # 高风险评分下限
    min_medium_score: float = 30.0         # 中风险评分下限

    # 环长度阈值
    min_cycle_length: int = 3              # 最小环长度
    max_cycle_length: int = 8              # 最大环长度


@dataclass
class Anomaly:
    """异常记录"""
    anomaly_id: str
    anomaly_type: AnomalyType
    anomaly_level: AnomalyLevel
    cycle: Cycle

    # 分类依据
    classification_reasons: List[str] = field(default_factory=list)
    risk_factors: List[str] = field(default_factory=list)

    # 关联信息
    involved_depts: List[str] = field(default_factory=list)
    involved_items: List[str] = field(default_factory=list)

    # 金额分析
    gross_amount: float = 0.0      # 总金额
    net_amount: float = 0.0       # 净金额
    hedge_ratio: float = 0.0       # 对冲比率

    def to_dict(self) -> Dict[str, Any]:
        return {
            "anomaly_id": self.anomaly_id,
            "anomaly_type": self.anomaly_type.value,
            "anomaly_level": self.anomaly_level.value,
            "cycle_id": self.cycle.cycle_id,
            "classification_reasons": self.classification_reasons,
            "risk_factors": self.risk_factors,
            "involved_depts": self.involved_depts,
            "involved_items": self.involved_items,
            "gross_amount": round(self.gross_amount, 2),
            "net_amount": round(self.net_amount, 2),
            "hedge_ratio": round(self.hedge_ratio, 4),
            "hedge_score": round(self.cycle.hedge_score, 2),
            "cycle_length": self.cycle.cycle_length,
            "path": self.cycle.path,
            "edge_details": [
                {
                    "source": e.source,
                    "target": e.target,
                    "weight": round(e.weight, 2),
                }
                for e in self.cycle.edges
            ]
        }


class AnomalyClassifier:
    """异常分类器"""

    def __init__(
        self,
        cycles: List[Cycle],
        thresholds: Optional[AnomalyThresholds] = None
    ):
        """
        初始化异常分类器

        Args:
            cycles: 环检测结果列表
            thresholds: 异常检测阈值配置
        """
        self.cycles = cycles
        self.thresholds = thresholds or AnomalyThresholds()
        self.anomalies: List[Anomaly] = []
        self._build_anomalies()

    def _build_anomalies(self):
        """从环构建异常记录"""
        for cycle in self.cycles:
            anomaly = self._classify_cycle(cycle)
            if anomaly:
                self.anomalies.append(anomaly)

        # 按风险等级和金额排序
        self.anomalies.sort(
            key=lambda a: (
                -self._level_priority(a.anomaly_level),
                -a.gross_amount
            )
        )

    def _level_priority(self, level: AnomalyLevel) -> int:
        """获取异常等级优先级"""
        priorities = {
            AnomalyLevel.CRITICAL: 0,
            AnomalyLevel.HIGH: 1,
            AnomalyLevel.MEDIUM: 2,
            AnomalyLevel.LOW: 3,
            AnomalyLevel.INFO: 4,
        }
        return priorities.get(level, 5)

    def _classify_cycle(self, cycle: Cycle) -> Optional[Anomaly]:
        """对单个环进行异常分类"""
        # 基础分类：基于对冲比率
        anomaly_type, reasons = self._determine_anomaly_type(cycle)

        if anomaly_type == AnomalyType.NORMAL or anomaly_type == AnomalyType.NORMAL_SIMPLE:
            return None

        # 确定异常等级
        anomaly_level = self._determine_anomaly_level(cycle, anomaly_type)

        # 计算风险因素
        risk_factors = self._identify_risk_factors(cycle, anomaly_type)

        # 构建异常记录
        anomaly_id = f"ANM{len(self.anomalies) + 1:04d}"
        anomaly = Anomaly(
            anomaly_id=anomaly_id,
            anomaly_type=anomaly_type,
            anomaly_level=anomaly_level,
            cycle=cycle,
            classification_reasons=reasons,
            risk_factors=risk_factors,
            involved_depts=cycle.dept_nodes,
            involved_items=cycle.charge_item_nodes,
            gross_amount=cycle.total_amount,
            net_amount=cycle.net_amount,
            hedge_ratio=cycle.hedge_ratio,
        )

        return anomaly

    def _determine_anomaly_type(
        self, cycle: Cycle
    ) -> Tuple[AnomalyType, List[str]]:
        """确定异常类型"""
        reasons = []
        hedge_ratio = cycle.hedge_ratio
        cycle_type = cycle.cycle_type
        cycle_length = cycle.cycle_length
        total_amount = cycle.total_amount
        depts = cycle.dept_nodes
        items = cycle.charge_item_nodes

        # 完全对冲
        if hedge_ratio >= self.thresholds.complete_hedge_ratio:
            reasons.append(f"对冲比率{hedge_ratio:.2%}达到完全对冲标准")

            if len(depts) > 1 and len(items) > 1:
                reasons.append(f"涉及多个科室({len(depts)})和多个收费项目({len(items)})的跨系统对冲")
                return AnomalyType.COMPLETE_HEDGE, reasons

            if len(depts) > 1:
                reasons.append(f"涉及{len(depts)}个科室的跨科室对冲")
                return AnomalyType.COMPLETE_HEDGE_DEPT, reasons

            if len(items) > 1:
                reasons.append(f"涉及{len(items)}个收费项目的跨项目对冲")
                return AnomalyType.COMPLETE_HEDGE_ITEM, reasons

            return AnomalyType.COMPLETE_HEDGE, reasons

        # 部分对冲
        if hedge_ratio >= self.thresholds.partial_hedge_ratio:
            reasons.append(f"对冲比率{hedge_ratio:.2%}属于部分对冲范围")

            if total_amount >= self.thresholds.high_amount_threshold:
                reasons.append(f"金额{total_amount:.2f}超过高金额阈值")
                return AnomalyType.PARTIAL_HEDGE_HIGH, reasons

            if len(depts) > 2 or len(items) > 2:
                reasons.append(f"多科室({len(depts)})/多项目({len(items)})参与")
                return AnomalyType.PARTIAL_HEDGE_CROSS, reasons

            return AnomalyType.PARTIAL_HEDGE, reasons

        # 疑似对冲
        if hedge_ratio >= self.thresholds.suspected_hedge_ratio:
            reasons.append(f"存在对冲迹象(比率{hedge_ratio:.2%})，但证据不充分")

            if cycle_length > 5:
                reasons.append(f"环长度{cycle_length}较大，可能存在其他解释")

            if total_amount < self.thresholds.min_anomaly_amount:
                reasons.append(f"金额较小({total_amount:.2f})，优先观察")
                return AnomalyType.SUSPECTED_HEDGE_WEAK, reasons

            return AnomalyType.SUSPECTED_HEDGE, reasons

        # 正常
        if cycle_type == CycleType.NORMAL_FLOW:
            return AnomalyType.NORMAL_SIMPLE, ["无对冲迹象"]

        return AnomalyType.NORMAL, ["不属于异常模式"]

    def _determine_anomaly_level(
        self, cycle: Cycle, anomaly_type: AnomalyType
    ) -> AnomalyLevel:
        """确定异常等级"""
        score = cycle.hedge_score
        amount = cycle.total_amount
        net_amount = abs(cycle.net_amount)

        # 极高金额直接Critical
        if amount >= self.thresholds.critical_amount_threshold:
            if score >= self.thresholds.min_high_score:
                return AnomalyLevel.CRITICAL

        # 高评分
        if score >= self.thresholds.min_critical_score:
            return AnomalyLevel.CRITICAL

        if score >= self.thresholds.min_high_score:
            if amount >= self.thresholds.high_amount_threshold:
                return AnomalyLevel.CRITICAL
            return AnomalyLevel.HIGH

        if score >= self.thresholds.min_medium_score:
            return AnomalyLevel.MEDIUM

        return AnomalyLevel.LOW

    def _identify_risk_factors(
        self, cycle: Cycle, anomaly_type: AnomalyType
    ) -> List[str]:
        """识别风险因素"""
        risk_factors = []

        # 金额相关风险
        if cycle.total_amount >= self.thresholds.critical_amount_threshold:
            risk_factors.append("极高金额，需立即关注")
        elif cycle.total_amount >= self.thresholds.high_amount_threshold:
            risk_factors.append("高金额，建议优先核查")

        # 对冲比率风险
        if cycle.hedge_ratio >= 0.95:
            risk_factors.append("对冲比率极高，几乎完全对冲")
        elif cycle.hedge_ratio >= 0.8:
            risk_factors.append("对冲比率很高")

        # 环结构风险
        if cycle.cycle_length <= 4:
            risk_factors.append("短环结构，更可疑")

        # 净金额风险（越接近零越可疑）
        if cycle.total_amount > 0:
            net_ratio = abs(cycle.net_amount) / cycle.total_amount
            if net_ratio < 0.05:
                risk_factors.append("净流入/流出几乎为零，对冲彻底")
            elif net_ratio < 0.1:
                risk_factors.append("净金额占比很低，对冲明显")

        # 多科室参与
        if len(cycle.dept_nodes) >= 3:
            risk_factors.append(f"涉及{len(cycle.dept_nodes)}个科室，范围广泛")

        return risk_factors

    def get_anomalies_by_level(
        self, level: AnomalyLevel
    ) -> List[Anomaly]:
        """获取指定异常等级的异常列表"""
        return [a for a in self.anomalies if a.anomaly_level == level]

    def get_anomalies_by_type(
        self, anomaly_type: AnomalyType
    ) -> List[Anomaly]:
        """获取指定类型的异常列表"""
        return [a for a in self.anomalies if a.anomaly_type == anomaly_type]

    def get_summary(self) -> Dict[str, Any]:
        """获取异常汇总统计"""
        if not self.anomalies:
            return {
                "total_anomalies": 0,
                "by_level": {},
                "by_type": {},
                "total_gross_amount": 0,
                "total_net_amount": 0,
                "high_priority_count": 0,
            }

        by_level = defaultdict(int)
        by_type = defaultdict(int)
        total_gross = 0.0
        total_net = 0.0

        for anomaly in self.anomalies:
            by_level[anomaly.anomaly_level.value] += 1
            by_type[anomaly.anomaly_type.value] += 1
            total_gross += anomaly.gross_amount
            total_net += anomaly.net_amount

        high_priority = (
            len(self.get_anomalies_by_level(AnomalyLevel.CRITICAL)) +
            len(self.get_anomalies_by_level(AnomalyLevel.HIGH))
        )

        return {
            "total_anomalies": len(self.anomalies),
            "by_level": dict(by_level),
            "by_type": dict(by_type),
            "total_gross_amount": round(total_gross, 2),
            "total_net_amount": round(total_net, 2),
            "high_priority_count": high_priority,
        }

    def get_report(self) -> Dict[str, Any]:
        """生成异常分析报告"""
        summary = self.get_summary()

        # 按等级分组的关键异常
        critical = self.get_anomalies_by_level(AnomalyLevel.CRITICAL)[:5]
        high = self.get_anomalies_by_level(AnomalyLevel.HIGH)[:5]
        medium = self.get_anomalies_by_level(AnomalyLevel.MEDIUM)[:5]

        return {
            "summary": summary,
            "critical_anomalies": [a.to_dict() for a in critical],
            "high_risk_anomalies": [a.to_dict() for a in high],
            "medium_risk_anomalies": [a.to_dict() for a in medium],
            "thresholds": {
                "complete_hedge_ratio": self.thresholds.complete_hedge_ratio,
                "partial_hedge_ratio": self.thresholds.partial_hedge_ratio,
                "suspected_hedge_ratio": self.thresholds.suspected_hedge_ratio,
                "high_amount_threshold": self.thresholds.high_amount_threshold,
                "critical_amount_threshold": self.thresholds.critical_amount_threshold,
            }
        }


def classify_anomalies(
    cycles: List[Cycle],
    thresholds: Optional[AnomalyThresholds] = None
) -> List[Anomaly]:
    """
    便捷函数：对环进行异常分类

    Args:
        cycles: 环列表
        thresholds: 阈值配置

    Returns:
        异常列表
    """
    classifier = AnomalyClassifier(cycles, thresholds)
    return classifier.anomalies


if __name__ == "__main__":
    import argparse
    import json

    parser = argparse.ArgumentParser(description="幽灵对冲异常分类")
    parser.add_argument("--cycles", required=True, help="环检测结果文件（JSON）")
    parser.add_argument("--output", help="输出文件路径")
    parser.add_argument("--min-ratio", type=float, help="最小对冲比率")
    parser.add_argument("--min-amount", type=float, help="最小金额")

    args = parser.parse_args()

    # 加载环数据
    with open(args.cycles, 'r', encoding='utf-8') as f:
        data = json.load(f)

    # 重建Cycle对象
    from .cycle_detector import Cycle, CycleType, CycleDirection, CycleDetector
    from .graph_builder import GraphEdge

    cycles = []
    for c_data in data.get("cycles", []):
        edges = [
            GraphEdge(
                source=e["source"],
                target=e["target"],
                weight=e["weight"],
                record_count=e.get("record_count", 1),
            )
            for e in c_data.get("edge_details", [])
        ]
        cycle = Cycle(
            cycle_id=c_data["cycle_id"],
            path=c_data["path"],
            edges=edges,
            total_amount=c_data["total_amount"],
            dept_nodes=c_data["dept_nodes"],
            charge_item_nodes=c_data["charge_item_nodes"],
            cycle_length=c_data["cycle_length"],
            direction=CycleDirection(c_data["direction"]),
            hedge_score=c_data["hedge_score"],
            cycle_type=CycleType(c_data["cycle_type"]),
            inflow_amount=c_data["inflow_amount"],
            outflow_amount=c_data["outflow_amount"],
            net_amount=c_data["net_amount"],
            hedge_ratio=c_data["hedge_ratio"],
        )
        cycles.append(cycle)

    # 分类
    thresholds = None
    if args.min_ratio or args.min_amount:
        thresholds = AnomalyThresholds(
            suspected_hedge_ratio=args.min_ratio or 0.3,
            min_anomaly_amount=args.min_amount or 100.0,
        )

    classifier = AnomalyClassifier(cycles, thresholds)

    # 输出结果
    result = {
        "summary": classifier.get_summary(),
        "report": classifier.get_report(),
    }

    if args.output:
        with open(args.output, 'w', encoding='utf-8') as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
        print(f"结果已保存到: {args.output}")
    else:
        print(json.dumps(result, ensure_ascii=False, indent=2))