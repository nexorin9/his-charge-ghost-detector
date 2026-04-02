"""
资金流向环检测算法
识别跨科室收费对冲模式，检测「挂A科收B科费用」等幽灵收费痕迹
"""

from typing import List, Dict, Any, Optional, Set, Tuple, Callable
from dataclasses import dataclass, field
from enum import Enum
from concurrent.futures import ProcessPoolExecutor, as_completed
import multiprocessing as mp
import networkx as nx
from collections import defaultdict
import random

from .graph_builder import BipartiteGraph, GraphEdge, NodeType


def _worker_find_cycles(
    start_nodes: List[str],
    graph_data: Dict[str, Any],
    max_length: int,
    min_amount: float
) -> List[List[str]]:
    """
    Worker function for parallel cycle detection.
    Runs in a separate process.
    """
    # Reconstruct graph in worker process
    from .graph_builder import BipartiteGraph
    graph = BipartiteGraph.from_dict(graph_data)

    # Build nx_graph locally
    nx_graph = nx.Graph()
    for node in graph.nodes:
        nx_graph.add_node(node.node_id, node_type=node.node_type.value)
    for edge in graph.edges:
        nx_graph.add_edge(edge.source, edge.target, weight=edge.weight)

    # Get node classifications
    dept_nodes = {n.node_id for n in graph.nodes if n.node_type == NodeType.DEPARTMENT}

    def get_neighbors(node_id):
        return list(nx_graph.neighbors(node_id))

    def is_dept(node_id):
        return node_id in dept_nodes

    def get_edge(source, target):
        for edge in graph.edges:
            if (edge.source == source and edge.target == target) or \
               (edge.source == target and edge.target == source):
                return edge
        return None

    def dfs_find(start, current, path, visited_edges):
        cycles = []
        if len(path) > max_length:
            return cycles

        for neighbor in get_neighbors(current):
            edge_key = (current, neighbor)
            if edge_key in visited_edges:
                continue

            if neighbor == start and len(path) >= 3:
                cycles.append(path + [neighbor])
            elif neighbor not in path:
                new_visited = visited_edges | {edge_key}
                cycles.extend(dfs_find(start, neighbor, path + [neighbor], new_visited))

        return cycles

    all_cycles = []
    for start_node in start_nodes:
        raw_cycles = dfs_find(start_node, start_node, [start_node], set())
        all_cycles.extend(raw_cycles)

    return all_cycles


class CycleType(Enum):
    """环类型枚举"""
    COMPLETE_HEDGE = "complete_hedge"      # 完全对冲：金额接近完全抵消
    PARTIAL_HEDGE = "partial_hedge"       # 部分对冲：金额部分重叠
    SUSPECTED_HEDGE = "suspected_hedge"   # 疑似对冲：存在对冲可能但不确定
    NORMAL_FLOW = "normal_flow"           # 正常资金流：非对冲


class CycleDirection(Enum):
    """环方向枚举"""
    DEPT_TO_DEPT = "dept_to_dept"         # 科室间循环
    ITEM_TO_ITEM = "item_to_item"         # 收费项目间循环
    MIXED = "mixed"                        # 混合方向


@dataclass
class Cycle:
    """资金流环"""
    cycle_id: str
    path: List[str]  # 节点ID列表，起点和终点相同
    edges: List[GraphEdge]  # 环包含的边
    total_amount: float  # 环内总金额
    dept_nodes: List[str]  # 经过的科室节点
    charge_item_nodes: List[str]  # 经过的收费项目节点
    cycle_length: int  # 环长度（边数）
    direction: CycleDirection
    hedge_score: float = 0.0  # 对冲强度评分 0-100
    cycle_type: CycleType = CycleType.NORMAL_FLOW

    # 对冲分析详情
    inflow_amount: float = 0.0   # 资金流入金额
    outflow_amount: float = 0.0  # 资金流出金额
    net_amount: float = 0.0      # 净金额（正值=净流入，负值=净流出）
    hedge_ratio: float = 0.0     # 对冲比率 0-1，完全对冲接近1

    def to_dict(self) -> Dict[str, Any]:
        return {
            "cycle_id": self.cycle_id,
            "path": self.path,
            "total_amount": round(self.total_amount, 2),
            "dept_nodes": self.dept_nodes,
            "charge_item_nodes": self.charge_item_nodes,
            "cycle_length": self.cycle_length,
            "direction": self.direction.value,
            "hedge_score": round(self.hedge_score, 2),
            "cycle_type": self.cycle_type.value,
            "inflow_amount": round(self.inflow_amount, 2),
            "outflow_amount": round(self.outflow_amount, 2),
            "net_amount": round(self.net_amount, 2),
            "hedge_ratio": round(self.hedge_ratio, 4),
            "edge_details": [
                {
                    "source": e.source,
                    "target": e.target,
                    "weight": round(e.weight, 2),
                    "record_count": e.record_count
                }
                for e in self.edges
            ]
        }


class CycleDetector:
    """环检测器"""

    def __init__(self, graph: BipartiteGraph):
        self.graph = graph
        self.nx_graph = graph.to_networkx()
        self.dept_nodes: Set[str] = set()
        self.charge_nodes: Set[str] = set()
        self._classify_nodes()

        # 缓存
        self._all_cycles: List[Cycle] = []
        self._hedge_cycles: List[Cycle] = []

    def _classify_nodes(self):
        """分类节点"""
        for node in self.graph.nodes:
            if node.node_type == NodeType.DEPARTMENT:
                self.dept_nodes.add(node.node_id)
            else:
                self.charge_nodes.add(node.node_id)

    def _get_neighbors(self, node_id: str) -> List[str]:
        """获取邻居节点"""
        return list(self.nx_graph.neighbors(node_id))

    def _get_edge(self, source: str, target: str) -> Optional[GraphEdge]:
        """获取边信息（支持双向查找，因为NetworkX图是无向的）"""
        for edge in self.graph.edges:
            # 直接匹配
            if edge.source == source and edge.target == target:
                return edge
            # 反向匹配（二部图中，边可以是反方向的）
            if edge.source == target and edge.target == source:
                return edge
        return None

    def _is_dept_node(self, node_id: str) -> bool:
        """判断是否为科室节点"""
        return node_id in self.dept_nodes

    def _is_charge_node(self, node_id: str) -> bool:
        """判断是否为收费项目节点"""
        return node_id in self.charge_nodes

    def _classify_cycle_direction(self, path: List[str]) -> CycleDirection:
        """分类环方向"""
        if len(path) < 3:
            return CycleDirection.MIXED

        # 检查路径中节点类型的交替模式
        node_types = [self._is_dept_node(n) for n in path[:-1]]  # 排除终点

        # 如果连续两个节点类型相同，则不是标准二部图交替
        for i in range(len(node_types) - 1):
            if node_types[i] == node_types[i + 1]:
                return CycleDirection.MIXED

        # 判断主要是科室到科室还是收费项到收费项
        dept_count = sum(1 for n in path[:-1] if self._is_dept_node(n))
        charge_count = len(path) - 1 - dept_count

        if dept_count > charge_count * 2:
            return CycleDirection.DEPT_TO_DEPT
        elif charge_count > dept_count * 2:
            return CycleDirection.ITEM_TO_ITEM
        else:
            return CycleDirection.MIXED

    def _calculate_hedge_metrics(self, path: List[str], edges: List[GraphEdge]) -> Tuple[float, float, float, float]:
        """
        计算对冲指标

        Returns:
            (inflow_amount, outflow_amount, net_amount, hedge_ratio)
        """
        if not edges:
            return 0.0, 0.0, 0.0, 0.0

        # 分析资金流向
        # 在二部图中，从科室到收费项目 = 资金流出（科室付费）
        # 从收费项目到科室 = 资金流入（科室收费）

        inflow = 0.0  # 净流入
        outflow = 0.0  # 净流出

        for edge in edges:
            # source是科室，target是收费项目：科室付钱给收费项目
            if self._is_dept_node(edge.source):
                outflow += edge.weight
            else:
                # source是收费项目，target是科室：科室收钱
                inflow += edge.weight

        net = inflow - outflow

        # 对冲比率：较小金额 / 较大金额，越接近1对冲越完全
        if max(inflow, outflow) > 0:
            hedge_ratio = min(inflow, outflow) / max(inflow, outflow)
        else:
            hedge_ratio = 0.0

        return inflow, outflow, net, hedge_ratio

    def _calculate_hedge_score(self, cycle: Cycle) -> float:
        """
        计算对冲强度评分 (0-100)

        考虑因素：
        1. 对冲比率（权重40%）：金额对冲程度
        2. 环长度（权重20%）：越短越可疑
        3. 金额规模（权重20%）：金额越大越重要
        4. 净金额（权重20%）：接近零说明完全对冲
        """
        # 对冲比率评分
        hedge_score = cycle.hedge_ratio * 40

        # 环长度评分（越短越可疑，3-4边最可疑）
        if cycle.cycle_length == 3:
            length_score = 20
        elif cycle.cycle_length == 4:
            length_score = 15
        elif cycle.cycle_length <= 6:
            length_score = 10
        else:
            length_score = 5
        hedge_score += length_score

        # 金额规模评分（归一化，金额越大评分越高）
        amount_score = min(cycle.total_amount / 10000 * 20, 20)
        hedge_score += amount_score

        # 净金额评分（越接近零评分越高）
        if cycle.total_amount > 0:
            net_ratio = abs(cycle.net_amount) / cycle.total_amount
            net_score = (1 - net_ratio) * 20
        else:
            net_score = 0
        hedge_score += net_score

        return min(hedge_score, 100)

    def _classify_cycle_type(self, cycle: Cycle) -> CycleType:
        """分类环类型"""
        if cycle.hedge_ratio >= 0.9 and abs(cycle.net_amount) < cycle.total_amount * 0.1:
            return CycleType.COMPLETE_HEDGE
        elif cycle.hedge_ratio >= 0.6:
            return CycleType.PARTIAL_HEDGE
        elif cycle.hedge_ratio >= 0.3:
            return CycleType.SUSPECTED_HEDGE
        else:
            return CycleType.NORMAL_FLOW

    def _build_cycle(self, path: List[str]) -> Optional[Cycle]:
        """从路径构建环对象"""
        if len(path) < 3 or path[0] != path[-1]:
            return None

        # 获取环的边
        edges = []
        for i in range(len(path) - 1):
            edge = self._get_edge(path[i], path[i + 1])
            if edge:
                edges.append(edge)

        if not edges:
            return None

        # 统计节点
        dept_nodes = [n for n in path[:-1] if self._is_dept_node(n)]
        charge_nodes = [n for n in path[:-1] if self._is_charge_node(n)]

        # 计算总金额
        total_amount = sum(e.weight for e in edges)

        # 计算对冲指标
        inflow, outflow, net, hedge_ratio = self._calculate_hedge_metrics(path, edges)

        # 创建环
        cycle_id = f"CY{len(self._all_cycles) + 1:04d}"
        cycle = Cycle(
            cycle_id=cycle_id,
            path=path,
            edges=edges,
            total_amount=total_amount,
            dept_nodes=dept_nodes,
            charge_item_nodes=charge_nodes,
            cycle_length=len(edges),
            direction=self._classify_cycle_direction(path),
            inflow_amount=inflow,
            outflow_amount=outflow,
            net_amount=net,
            hedge_ratio=hedge_ratio,
        )

        # 计算评分和类型
        cycle.hedge_score = self._calculate_hedge_score(cycle)
        cycle.cycle_type = self._classify_cycle_type(cycle)

        return cycle

    def _dfs_find_cycles(
        self,
        start_node: str,
        current_node: str,
        path: List[str],
        visited_edges: Set[Tuple[str, str]],
        max_length: int = 8,
        min_amount: float = 0
    ) -> List[List[str]]:
        """DFS寻找所有简单环"""
        cycles = []

        # 达到最大长度限制
        if len(path) > max_length:
            return cycles

        # 遍历所有邻居
        for neighbor in self._get_neighbors(current_node):
            edge_key = (current_node, neighbor)

            # 避免重复边（但允许不同边前往同一节点）
            if edge_key in visited_edges:
                continue

            if neighbor == start_node and len(path) >= 3:
                # 找到环
                cycles.append(path + [neighbor])
            elif neighbor not in path:  # 避免节点重复
                new_visited = visited_edges | {edge_key}
                cycles.extend(
                    self._dfs_find_cycles(
                        start_node, neighbor, path + [neighbor],
                        new_visited, max_length, min_amount
                    )
                )

        return cycles

    def find_all_cycles(
        self,
        max_length: int = 8,
        min_amount: float = 0,
        min_hedge_score: float = 0,
        min_cycle_length: int = 3
    ) -> List[Cycle]:
        """
        查找所有满足条件的环

        Args:
            max_length: 最大环长度（边数）
            min_amount: 最小环金额
            min_hedge_score: 最小对冲评分
            min_cycle_length: 最小环长度（边数）

        Returns:
            环列表
        """
        self._all_cycles = []
        cycle_map = {}  # 用于去重，基于边的集合

        # 从每个科室节点开始寻找
        for start_node in self.dept_nodes:
            raw_cycles = self._dfs_find_cycles(
                start_node, start_node, [start_node],
                set(), max_length, min_amount
            )

            for path in raw_cycles:
                cycle = self._build_cycle(path)
                if cycle:
                    # 去重检查（基于边的集合）
                    edge_set = frozenset((e.source, e.target) for e in cycle.edges)
                    if edge_set not in cycle_map:
                        cycle_map[edge_set] = cycle
                        self._all_cycles.append(cycle)

        # 过滤和排序
        self._all_cycles = [
            c for c in self._all_cycles
            if c.total_amount >= min_amount
            and c.hedge_score >= min_hedge_score
            and c.cycle_length >= min_cycle_length
        ]

        # 按对冲评分降序排序（优化：使用归一化键避免重复计算）
        self._all_cycles = self._optimized_sort(self._all_cycles)

        return self._all_cycles

    def _optimized_sort(self, cycles: List[Cycle]) -> List[Cycle]:
        """
        优化排序：使用预计算的归一化分数进行排序，减少重复计算
        """
        # 预计算归一化排序键
        if not cycles:
            return cycles

        max_hedge_score = max(c.hedge_score for c in cycles) or 1
        max_amount = max(c.total_amount for c in cycles) or 1
        max_length = max(c.cycle_length for c in cycles) or 1

        # 组合键：(hedge_score归一化, amount归一化, 环长度平方根的倒数)
        def sort_key(c: Cycle) -> Tuple[float, float, float]:
            norm_hedge = c.hedge_score / max_hedge_score
            norm_amount = c.total_amount / max_amount
            # 短环权重更高
            length_factor = 1.0 / (c.cycle_length ** 0.5)
            return (norm_hedge, norm_amount, length_factor)

        return sorted(cycles, key=sort_key, reverse=True)

    def find_cycles_sampled(
        self,
        sample_ratio: float = 0.3,
        max_length: int = 8,
        min_amount: float = 0,
        min_hedge_score: float = 0,
        min_cycle_length: int = 3,
        seed: Optional[int] = None
    ) -> List[Cycle]:
        """
        采样检测：在大规模图上使用采样策略加速环检测

        适用于节点数量 > 100 的场景，通过采样减少搜索空间。

        Args:
            sample_ratio: 采样比例（0-1），默认0.3
            max_length: 最大环长度（边数）
            min_amount: 最小环金额
            min_hedge_score: 最小对冲评分
            min_cycle_length: 最小环长度（边数）
            seed: 随机种子（用于复现）

        Returns:
            采样检测到的环列表
        """
        if seed is not None:
            random.seed(seed)

        self._all_cycles = []
        cycle_map = {}

        # 计算采样数量
        total_depts = len(self.dept_nodes)
        sample_size = max(1, int(total_depts * sample_ratio))

        # 按度数排序，优先采样高度数节点（更可能参与环）
        dept_by_degree = []
        for dept in self.dept_nodes:
            degree = len(self._get_neighbors(dept))
            dept_by_degree.append((degree, dept))
        dept_by_degree.sort(reverse=True)

        # 选择前sample_size个高度数节点
        sampled_depts = [dept for _, dept in dept_by_degree[:sample_size]]

        # 剩余节点作为补充采样
        remaining_depts = [d for d in self.dept_nodes if d not in sampled_depts]
        additional_sample = max(0, sample_size - len(sampled_depts))
        if remaining_depts and additional_sample > 0:
            sampled_depts.extend(random.sample(remaining_depts, min(additional_sample, len(remaining_depts))))

        # 从采样的科室节点开始寻找
        for start_node in sampled_depts:
            raw_cycles = self._dfs_find_cycles(
                start_node, start_node, [start_node],
                set(), max_length, min_amount
            )

            for path in raw_cycles:
                cycle = self._build_cycle(path)
                if cycle:
                    edge_set = frozenset((e.source, e.target) for e in cycle.edges)
                    if edge_set not in cycle_map:
                        cycle_map[edge_set] = cycle
                        self._all_cycles.append(cycle)

        # 过滤
        self._all_cycles = [
            c for c in self._all_cycles
            if c.total_amount >= min_amount
            and c.hedge_score >= min_hedge_score
            and c.cycle_length >= min_cycle_length
        ]

        self._all_cycles = self._optimized_sort(self._all_cycles)

        return self._all_cycles

    def find_cycles_parallel(
        self,
        max_workers: Optional[int] = None,
        max_length: int = 8,
        min_amount: float = 0,
        min_hedge_score: float = 0,
        min_cycle_length: int = 3
    ) -> List[Cycle]:
        """
        并行检测：使用多进程并行化环检测

        适用于大规模图检测，可以显著加速。

        Args:
            max_workers: 最大工作进程数，默认CPU核心数
            max_length: 最大环长度（边数）
            min_amount: 最小环金额
            min_hedge_score: 最小对冲评分
            min_cycle_length: 最小环长度（边数）

        Returns:
            检测到的环列表
        """
        if max_workers is None:
            max_workers = mp.cpu_count()

        # 限制工作进程数
        max_workers = min(max_workers, mp.cpu_count(), len(self.dept_nodes))

        # 划分节点给各个工作进程
        dept_list = list(self.dept_nodes)
        chunk_size = max(1, len(dept_list) // max_workers)
        node_chunks = [
            dept_list[i:i + chunk_size]
            for i in range(0, len(dept_list), chunk_size)
        ]

        # 准备图数据（可序列化）
        graph_data = self.graph.to_dict()

        all_raw_cycles = []

        # 使用进程池并行检测
        with ProcessPoolExecutor(max_workers=max_workers) as executor:
            futures = {
                executor.submit(
                    _worker_find_cycles,
                    chunk,
                    graph_data,
                    max_length,
                    min_amount
                ): chunk
                for chunk in node_chunks
            }

            for future in as_completed(futures):
                try:
                    cycles = future.result()
                    all_raw_cycles.extend(cycles)
                except Exception as e:
                    # 单个进程失败不影响整体
                    pass

        # 在主进程中构建环对象
        self._all_cycles = []
        cycle_map = {}

        for path in all_raw_cycles:
            cycle = self._build_cycle(path)
            if cycle:
                edge_set = frozenset((e.source, e.target) for e in cycle.edges)
                if edge_set not in cycle_map:
                    cycle_map[edge_set] = cycle
                    self._all_cycles.append(cycle)

        # 过滤
        self._all_cycles = [
            c for c in self._all_cycles
            if c.total_amount >= min_amount
            and c.hedge_score >= min_hedge_score
            and c.cycle_length >= min_cycle_length
        ]

        self._all_cycles = self._optimized_sort(self._all_cycles)

        return self._all_cycles

    def find_hedge_cycles(
        self,
        min_hedge_ratio: float = 0.3,
        min_amount: float = 0,
        min_score: float = 30
    ) -> List[Cycle]:
        """
        查找对冲环（快速查询）

        Args:
            min_hedge_ratio: 最小对冲比率
            min_amount: 最小环金额
            min_score: 最小对冲评分

        Returns:
            对冲环列表
        """
        if not self._all_cycles:
            self.find_all_cycles()

        self._hedge_cycles = [
            c for c in self._all_cycles
            if c.hedge_ratio >= min_hedge_ratio
            and c.total_amount >= min_amount
            and c.hedge_score >= min_score
        ]

        return self._hedge_cycles

    def get_cycle_statistics(self) -> Dict[str, Any]:
        """获取环统计信息"""
        if not self._all_cycles:
            return {
                "total_cycles": 0,
                "hedge_cycles": 0,
                "by_type": {},
                "by_length": {},
                "total_amount": 0,
                "avg_hedge_score": 0,
            }

        by_type = defaultdict(int)
        by_length = defaultdict(int)

        for cycle in self._all_cycles:
            by_type[cycle.cycle_type.value] += 1
            by_length[cycle.cycle_length] += 1

        hedge_count = sum(1 for c in self._all_cycles if c.cycle_type != CycleType.NORMAL_FLOW)

        return {
            "total_cycles": len(self._all_cycles),
            "hedge_cycles": hedge_count,
            "by_type": dict(by_type),
            "by_length": dict(by_length),
            "total_amount": round(sum(c.total_amount for c in self._all_cycles), 2),
            "avg_hedge_score": round(
                sum(c.hedge_score for c in self._all_cycles) / len(self._all_cycles), 2
            ) if self._all_cycles else 0,
        }

    def get_hedge_report(self) -> Dict[str, Any]:
        """生成对冲分析报告"""
        if not self._hedge_cycles:
            self.find_hedge_cycles()

        if not self._hedge_cycles:
            return {
                "summary": "未发现明显的对冲模式",
                "cycle_count": 0,
                "total_hedge_amount": 0,
                "top_cycles": []
            }

        # 按金额排序取前10
        top_cycles = sorted(
            self._hedge_cycles,
            key=lambda c: c.total_amount,
            reverse=True
        )[:10]

        return {
            "summary": f"发现 {len(self._hedge_cycles)} 个可疑对冲环",
            "cycle_count": len(self._hedge_cycles),
            "total_hedge_amount": round(sum(c.total_amount for c in self._hedge_cycles), 2),
            "complete_hedge_count": sum(1 for c in self._hedge_cycles if c.cycle_type == CycleType.COMPLETE_HEDGE),
            "partial_hedge_count": sum(1 for c in self._hedge_cycles if c.cycle_type == CycleType.PARTIAL_HEDGE),
            "suspected_hedge_count": sum(1 for c in self._hedge_cycles if c.cycle_type == CycleType.SUSPECTED_HEDGE),
            "top_cycles": [c.to_dict() for c in top_cycles]
        }


def detect_cycles(
    graph: BipartiteGraph,
    max_length: int = 8,
    min_amount: float = 0,
    min_score: float = 0,
    min_cycle_length: int = 3
) -> List[Cycle]:
    """
    便捷函数：检测资金流环

    Args:
        graph: 二部图
        max_length: 最大环长度
        min_amount: 最小环金额
        min_score: 最小对冲评分
        min_cycle_length: 最小环长度

    Returns:
        环列表
    """
    detector = CycleDetector(graph)
    return detector.find_all_cycles(max_length, min_amount, min_score, min_cycle_length)


def detect_cycles_sampled(
    graph: BipartiteGraph,
    sample_ratio: float = 0.3,
    max_length: int = 8,
    min_amount: float = 0,
    min_score: float = 0,
    min_cycle_length: int = 3,
    seed: Optional[int] = None
) -> List[Cycle]:
    """
    便捷函数：采样检测资金流环（大数据集优化）

    适用于节点数量 > 100 的场景，通过采样减少搜索时间。

    Args:
        graph: 二部图
        sample_ratio: 采样比例（0-1），默认0.3
        max_length: 最大环长度
        min_amount: 最小环金额
        min_score: 最小对冲评分
        min_cycle_length: 最小环长度
        seed: 随机种子（用于复现）

    Returns:
        采样检测到的环列表
    """
    detector = CycleDetector(graph)
    return detector.find_cycles_sampled(
        sample_ratio, max_length, min_amount, min_score, min_cycle_length, seed
    )


def detect_cycles_parallel(
    graph: BipartiteGraph,
    max_workers: Optional[int] = None,
    max_length: int = 8,
    min_amount: float = 0,
    min_score: float = 0,
    min_cycle_length: int = 3
) -> List[Cycle]:
    """
    便捷函数：并行检测资金流环（多进程优化）

    适用于大规模图检测，使用多进程加速。

    Args:
        graph: 二部图
        max_workers: 最大工作进程数，默认CPU核心数
        max_length: 最大环长度
        min_amount: 最小环金额
        min_score: 最小对冲评分
        min_cycle_length: 最小环长度

    Returns:
        检测到的环列表
    """
    detector = CycleDetector(graph)
    return detector.find_cycles_parallel(
        max_workers, max_length, min_amount, min_score, min_cycle_length
    )


def find_hedge_cycles(
    graph: BipartiteGraph,
    min_hedge_ratio: float = 0.3,
    min_amount: float = 0,
    min_score: float = 30
) -> List[Cycle]:
    """
    便捷函数：查找对冲环

    Args:
        graph: 二部图
        min_hedge_ratio: 最小对冲比率
        min_amount: 最小环金额
        min_score: 最小对冲评分

    Returns:
        对冲环列表
    """
    detector = CycleDetector(graph)
    detector.find_all_cycles()
    return detector.find_hedge_cycles(min_hedge_ratio, min_amount, min_score)


if __name__ == "__main__":
    import argparse
    import json

    parser = argparse.ArgumentParser(description="资金流向环检测")
    parser.add_argument("--graph", required=True, help="图文件路径（JSON）")
    parser.add_argument("--output", help="输出文件路径")
    parser.add_argument("--max-length", type=int, default=8, help="最大环长度")
    parser.add_argument("--min-amount", type=float, default=0, help="最小环金额")
    parser.add_argument("--min-score", type=float, default=0, help="最小对冲评分")
    parser.add_argument("--min-cycle-length", type=int, default=3, help="最小环长度")
    parser.add_argument("--hedge-only", action="store_true", help="仅显示对冲环")

    args = parser.parse_args()

    # 加载图
    from .graph_builder import GraphBuilder

    builder = GraphBuilder()
    graph = builder.load(args.graph)

    # 检测环
    detector = CycleDetector(graph)

    if args.hedge_only:
        cycles = detector.find_hedge_cycles(min_score=args.min_score, min_amount=args.min_amount)
    else:
        cycles = detector.find_all_cycles(
            max_length=args.max_length,
            min_amount=args.min_amount,
            min_hedge_score=args.min_score,
            min_cycle_length=args.min_cycle_length
        )

    # 输出结果
    result = {
        "statistics": detector.get_cycle_statistics(),
        "report": detector.get_hedge_report(),
        "cycles": [c.to_dict() for c in cycles[:50]]  # 最多50个
    }

    if args.output:
        with open(args.output, 'w', encoding='utf-8') as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
        print(f"结果已保存到: {args.output}")
    else:
        print(json.dumps(result, ensure_ascii=False, indent=2))