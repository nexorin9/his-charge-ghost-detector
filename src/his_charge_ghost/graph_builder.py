"""
科室-收费项目二部图构建器
基于收费记录构建科室-收费项目的加权二部图，用于后续环检测和异常分析
"""

import json
import csv
from pathlib import Path
from typing import List, Dict, Any, Optional, Set, Tuple
from dataclasses import dataclass, field, asdict
from enum import Enum
import networkx as nx


class NodeType(Enum):
    """节点类型枚举"""
    DEPARTMENT = "department"
    CHARGE_ITEM = "charge_item"


@dataclass
class GraphNode:
    """图节点"""
    node_id: str
    node_type: NodeType
    name: str
    category: Optional[str] = None
    attributes: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "node_id": self.node_id,
            "node_type": self.node_type.value,
            "name": self.name,
            "category": self.category,
            "attributes": self.attributes,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'GraphNode':
        return cls(
            node_id=data["node_id"],
            node_type=NodeType(data["node_type"]),
            name=data["name"],
            category=data.get("category"),
            attributes=data.get("attributes", {}),
        )


@dataclass
class GraphEdge:
    """图边（加权边）"""
    source: str  # 科室节点ID
    target: str  # 收费项目节点ID
    weight: float  # 收费金额汇总
    record_count: int = 1  # 收费记录条数
    attributes: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'GraphEdge':
        return cls(**data)


@dataclass
class BipartiteGraph:
    """二部图结构"""
    nodes: List[GraphNode] = field(default_factory=list)
    edges: List[GraphEdge] = field(default_factory=list)

    # 索引缓存
    _node_index: Dict[str, GraphNode] = field(default_factory=dict, repr=False)
    _dept_nodes: Dict[str, GraphNode] = field(default_factory=dict, repr=False)
    _charge_item_nodes: Dict[str, GraphNode] = field(default_factory=dict, repr=False)

    # 边索引缓存 - O(1) 查找
    _edge_index: Dict[Tuple[str, str], GraphEdge] = field(default_factory=dict, repr=False)
    # 邻接表 - O(1) 获取某科室的所有边
    _dept_adj: Dict[str, List[GraphEdge]] = field(default_factory=dict, repr=False)
    # 邻接表 - O(1) 获取某收费项目的所有边
    _charge_adj: Dict[str, List[GraphEdge]] = field(default_factory=dict, repr=False)

    def __post_init__(self):
        self._rebuild_index()

    def _rebuild_index(self):
        """重建索引缓存"""
        self._node_index.clear()
        self._dept_nodes.clear()
        self._charge_item_nodes.clear()
        self._edge_index.clear()
        self._dept_adj.clear()
        self._charge_adj.clear()

        for node in self.nodes:
            self._node_index[node.node_id] = node
            if node.node_type == NodeType.DEPARTMENT:
                self._dept_nodes[node.node_id] = node
            else:
                self._charge_item_nodes[node.node_id] = node

        for edge in self.edges:
            key = (edge.source, edge.target)
            self._edge_index[key] = edge
            if edge.source not in self._dept_adj:
                self._dept_adj[edge.source] = []
            self._dept_adj[edge.source].append(edge)
            if edge.target not in self._charge_adj:
                self._charge_adj[edge.target] = []
            self._charge_adj[edge.target].append(edge)

    def add_node(self, node: GraphNode):
        """添加节点"""
        if node.node_id not in self._node_index:
            self.nodes.append(node)
            self._node_index[node.node_id] = node
            if node.node_type == NodeType.DEPARTMENT:
                self._dept_nodes[node.node_id] = node
            else:
                self._charge_item_nodes[node.node_id] = node

    def add_edge(self, edge: GraphEdge):
        """添加边（如果已存在则合并权重）- O(1) 操作"""
        key = (edge.source, edge.target)

        if key in self._edge_index:
            # O(1) 查找已存在边
            existing_edge = self._edge_index[key]
            existing_edge.weight += edge.weight
            existing_edge.record_count += edge.record_count
        else:
            # 添加新边
            self._edge_index[key] = edge
            self.edges.append(edge)

            # 更新邻接表
            if edge.source not in self._dept_adj:
                self._dept_adj[edge.source] = []
            self._dept_adj[edge.source].append(edge)

            if edge.target not in self._charge_adj:
                self._charge_adj[edge.target] = []
            self._charge_adj[edge.target].append(edge)

    def get_node(self, node_id: str) -> Optional[GraphNode]:
        """获取节点"""
        return self._node_index.get(node_id)

    def get_dept_nodes(self) -> List[GraphNode]:
        """获取所有科室节点"""
        return list(self._dept_nodes.values())

    def get_charge_item_nodes(self) -> List[GraphNode]:
        """获取所有收费项目节点"""
        return list(self._charge_item_nodes.values())

    def get_dept_edges(self, dept_id: str) -> List[GraphEdge]:
        """获取指定科室的所有边 - O(1)"""
        return self._dept_adj.get(dept_id, [])

    def get_charge_item_edges(self, charge_item_id: str) -> List[GraphEdge]:
        """获取指定收费项目的所有边 - O(1)"""
        return self._charge_adj.get(charge_item_id, [])

    def get_edge(self, source: str, target: str) -> Optional[GraphEdge]:
        """获取指定边 - O(1)"""
        return self._edge_index.get((source, target))

    def get_statistics(self) -> Dict[str, Any]:
        """获取图统计信息"""
        dept_nodes = self.get_dept_nodes()
        charge_item_nodes = self.get_charge_item_nodes()

        total_edges = len(self.edges)
        total_weight = sum(e.weight for e in self.edges)

        # 使用邻接表计算度数
        dept_degrees = [len(self._dept_adj.get(d.node_id, [])) for d in dept_nodes]
        charge_degrees = [len(self._charge_adj.get(c.node_id, [])) for c in charge_item_nodes]

        return {
            "dept_count": len(dept_nodes),
            "charge_item_count": len(charge_item_nodes),
            "edge_count": total_edges,
            "total_amount": round(total_weight, 2),
            "avg_degree": round(sum(dept_degrees) / len(dept_degrees), 2) if dept_degrees else 0,
            "avg_charge_degree": round(sum(charge_degrees) / len(charge_degrees), 2) if charge_degrees else 0,
            "max_dept_degree": max(dept_degrees) if dept_degrees else 0,
            "max_charge_degree": max(charge_degrees) if charge_degrees else 0,
        }

    def to_dict(self) -> Dict[str, Any]:
        """序列化为字典"""
        return {
            "nodes": [n.to_dict() for n in self.nodes],
            "edges": [e.to_dict() for e in self.edges],
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'BipartiteGraph':
        """从字典反序列化"""
        nodes = [GraphNode.from_dict(n) for n in data.get("nodes", [])]
        edges = [GraphEdge.from_dict(e) for e in data.get("edges", [])]
        return cls(nodes=nodes, edges=edges)

    def to_networkx(self) -> nx.Graph:
        """
        转换为 NetworkX 图
        用于环检测等图算法
        """
        G = nx.Graph()

        # 添加节点
        for node in self.nodes:
            G.add_node(
                node.node_id,
                node_type=node.node_type.value,
                name=node.name,
                category=node.category,
            )

        # 添加边（带权重）
        for edge in self.edges:
            G.add_edge(
                edge.source,
                edge.target,
                weight=edge.weight,
                record_count=edge.record_count,
            )

        return G

    @classmethod
    def from_networkx(cls, G: nx.Graph) -> 'BipartiteGraph':
        """从 NetworkX 图转换回来"""
        nodes = []
        edges = []

        for node_id, attrs in G.nodes(data=True):
            node_type = NodeType.DEPARTMENT if attrs.get("node_type") == "department" else NodeType.CHARGE_ITEM
            nodes.append(GraphNode(
                node_id=node_id,
                node_type=node_type,
                name=attrs.get("name", node_id),
                category=attrs.get("category"),
            ))

        for source, target, attrs in G.edges(data=True):
            edges.append(GraphEdge(
                source=source,
                target=target,
                weight=attrs.get("weight", 0),
                record_count=attrs.get("record_count", 1),
            ))

        return cls(nodes=nodes, edges=edges)


class GraphBuilder:
    """图构建器"""

    def __init__(self):
        self.graph = BipartiteGraph()

    def build_from_records(
        self,
        records: List[Dict[str, Any]],
        dept_category_map: Optional[Dict[str, str]] = None,
        show_progress: bool = False
    ) -> BipartiteGraph:
        """
        从收费记录构建二部图（优化版本）

        Args:
            records: 收费记录列表
            dept_category_map: 科室-类别映射（如 {"D001": "内科", "D006": "外科"}）
            show_progress: 是否显示进度

        Returns:
            构建好的二部图
        """
        dept_category_map = dept_category_map or {}

        # 预分配节点收集，避免重复查找
        new_dept_nodes: Dict[str, GraphNode] = {}
        new_charge_nodes: Dict[str, GraphNode] = {}
        # 边聚合（使用与graph内部相同的索引结构）
        edge_agg: Dict[Tuple[str, str], Dict[str, Any]] = {}

        total = len(records)

        for i, record in enumerate(records):
            if show_progress and (i + 1) % 10000 == 0:
                print(f"  进度: {i + 1}/{total} 条记录已处理")

            dept_id = record["dept_id"]
            dept_name = record["dept_name"]
            charge_item_id = record["charge_item_id"]
            charge_item_name = record["charge_item_name"]
            total_amount = record["total_amount"]

            # 批量添加科室节点（延迟索引更新）
            if dept_id not in self.graph._dept_nodes and dept_id not in new_dept_nodes:
                new_dept_nodes[dept_id] = GraphNode(
                    node_id=dept_id,
                    node_type=NodeType.DEPARTMENT,
                    name=dept_name,
                    category=dept_category_map.get(dept_id),
                )

            # 批量添加收费项目节点
            if charge_item_id not in self.graph._charge_item_nodes and charge_item_id not in new_charge_nodes:
                new_charge_nodes[charge_item_id] = GraphNode(
                    node_id=charge_item_id,
                    node_type=NodeType.CHARGE_ITEM,
                    name=charge_item_name,
                )

            # 聚合边权重
            key = (dept_id, charge_item_id)
            if key not in edge_agg:
                edge_agg[key] = {"weight": 0.0, "record_count": 0}
            edge_agg[key]["weight"] += total_amount
            edge_agg[key]["record_count"] += 1

        # 批量添加节点到图
        for node in new_dept_nodes.values():
            self.graph.add_node(node)
        for node in new_charge_nodes.values():
            self.graph.add_node(node)

        # 批量添加边
        for (dept_id, charge_item_id), agg in edge_agg.items():
            self.graph.add_edge(GraphEdge(
                source=dept_id,
                target=charge_item_id,
                weight=agg["weight"],
                record_count=agg["record_count"],
            ))

        return self.graph

    def build_incremental(
        self,
        new_records: List[Dict[str, Any]],
        dept_category_map: Optional[Dict[str, str]] = None
    ) -> BipartiteGraph:
        """
        增量添加记录到现有图（不重建索引）

        Args:
            new_records: 新增收费记录
            dept_category_map: 科室-类别映射

        Returns:
            更新后的图
        """
        return self.build_from_records(new_records, dept_category_map)

    def save(self, file_path: str):
        """
        保存图到文件

        Args:
            file_path: 文件路径（.json 或 .csv）
        """
        path = Path(file_path)
        suffix = path.suffix.lower()

        if suffix == ".json":
            with open(file_path, 'w', encoding='utf-8') as f:
                json.dump(self.graph.to_dict(), f, ensure_ascii=False, indent=2)
        elif suffix == ".csv":
            # 保存边表
            with open(file_path, 'w', encoding='utf-8', newline='') as f:
                writer = csv.writer(f)
                writer.writerow(["source", "target", "weight", "record_count"])
                for edge in self.graph.edges:
                    writer.writerow([edge.source, edge.target, edge.weight, edge.record_count])
        else:
            raise ValueError(f"不支持的文件格式: {suffix}，仅支持 .json 和 .csv")

    def load(self, file_path: str) -> BipartiteGraph:
        """
        从文件加载图

        Args:
            file_path: 文件路径（.json 或 .csv）

        Returns:
            加载的图
        """
        path = Path(file_path)
        suffix = path.suffix.lower()

        if suffix == ".json":
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            self.graph = BipartiteGraph.from_dict(data)
        elif suffix == ".csv":
            # 加载边表（需要节点信息通过其他方式提供）
            edges = []
            with open(file_path, 'r', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                for row in reader:
                    edges.append(GraphEdge(
                        source=row["source"],
                        target=row["target"],
                        weight=float(row["weight"]),
                        record_count=int(row["record_count"]),
                    ))
            self.graph.edges = edges
            self.graph._rebuild_index()
        else:
            raise ValueError(f"不支持的文件格式: {suffix}，仅支持 .json 和 .csv")

        return self.graph

    def get_graph(self) -> BipartiteGraph:
        """获取构建好的图"""
        return self.graph


def build_charge_graph(
    records: List[Dict[str, Any]],
    dept_category_map: Optional[Dict[str, str]] = None
) -> BipartiteGraph:
    """
    便捷函数：从收费记录构建二部图

    Args:
        records: 收费记录列表
        dept_category_map: 科室-类别映射

    Returns:
        构建好的二部图
    """
    builder = GraphBuilder()
    return builder.build_from_records(records, dept_category_map)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="科室-收费项目二部图构建器")
    parser.add_argument("--input", required=True, help="收费数据文件（CSV或JSON）")
    parser.add_argument("--output", required=True, help="输出图文件路径")
    parser.add_argument("--format", choices=["json", "csv"], default="json", help="输出格式")

    args = parser.parse_args()

    # 加载数据
    from .data_loader import load_charge_data

    records, errors = load_charge_data(args.input)
    if errors:
        print("数据加载错误:")
        for err in errors:
            print(f"  - {err}")

    if records:
        # 构建图
        builder = GraphBuilder()
        graph = builder.build_from_records(records)

        # 保存
        builder.save(args.output)

        # 显示统计
        stats = graph.get_statistics()
        print(f"\n图构建完成:")
        print(f"  科室节点: {stats['dept_count']}")
        print(f"  收费项目节点: {stats['charge_item_count']}")
        print(f"  边数: {stats['edge_count']}")
        print(f"  总金额: {stats['total_amount']}")
        print(f"  平均科室度: {stats['avg_degree']}")
        print(f"  平均收费项目度: {stats['avg_charge_degree']}")