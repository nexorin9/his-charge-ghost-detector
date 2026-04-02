"""
图构建器单元测试
"""

import json
import tempfile
import os
from pathlib import Path

import pytest

# 添加src目录到Python路径
import sys
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from his_charge_ghost.graph_builder import (
    GraphBuilder,
    GraphNode,
    GraphEdge,
    BipartiteGraph,
    NodeType,
    build_charge_graph,
)


class TestGraphNode:
    """图节点测试"""

    def test_create_dept_node(self):
        """测试创建科室节点"""
        node = GraphNode(
            node_id="D001",
            node_type=NodeType.DEPARTMENT,
            name="心内科",
            category="内科"
        )
        assert node.node_id == "D001"
        assert node.node_type == NodeType.DEPARTMENT
        assert node.name == "心内科"
        assert node.category == "内科"

    def test_create_charge_node(self):
        """测试创建收费项目节点"""
        node = GraphNode(
            node_id="C001",
            node_type=NodeType.CHARGE_ITEM,
            name="心电图检查"
        )
        assert node.node_id == "C001"
        assert node.node_type == NodeType.CHARGE_ITEM

    def test_node_to_dict(self):
        """测试节点序列化"""
        node = GraphNode(
            node_id="D001",
            node_type=NodeType.DEPARTMENT,
            name="心内科",
            category="内科"
        )
        d = node.to_dict()
        assert d["node_id"] == "D001"
        assert d["node_type"] == "department"
        assert d["name"] == "心内科"
        assert d["category"] == "内科"

    def test_node_from_dict(self):
        """测试节点反序列化"""
        d = {
            "node_id": "D001",
            "node_type": "department",
            "name": "心内科",
            "category": "内科",
            "attributes": {}
        }
        node = GraphNode.from_dict(d)
        assert node.node_id == "D001"
        assert node.node_type == NodeType.DEPARTMENT


class TestGraphEdge:
    """图边测试"""

    def test_create_edge(self):
        """测试创建边"""
        edge = GraphEdge(
            source="D001",
            target="C001",
            weight=500.0,
            record_count=10
        )
        assert edge.source == "D001"
        assert edge.target == "C001"
        assert edge.weight == 500.0
        assert edge.record_count == 10

    def test_edge_to_dict(self):
        """测试边序列化"""
        edge = GraphEdge(
            source="D001",
            target="C001",
            weight=500.0,
            record_count=10
        )
        d = edge.to_dict()
        assert d["source"] == "D001"
        assert d["target"] == "C001"
        assert d["weight"] == 500.0

    def test_edge_from_dict(self):
        """测试边反序列化"""
        d = {
            "source": "D001",
            "target": "C001",
            "weight": 500.0,
            "record_count": 10,
            "attributes": {}
        }
        edge = GraphEdge.from_dict(d)
        assert edge.source == "D001"
        assert edge.weight == 500.0


class TestBipartiteGraph:
    """二部图测试"""

    def setup_method(self):
        self.graph = BipartiteGraph()

    def test_add_node(self):
        """测试添加节点"""
        node = GraphNode(
            node_id="D001",
            node_type=NodeType.DEPARTMENT,
            name="心内科"
        )
        self.graph.add_node(node)
        assert len(self.graph.nodes) == 1
        assert self.graph.get_node("D001") == node

    def test_add_duplicate_node(self):
        """测试添加重复节点"""
        node1 = GraphNode("D001", NodeType.DEPARTMENT, "心内科")
        node2 = GraphNode("D001", NodeType.DEPARTMENT, "心内科2")
        self.graph.add_node(node1)
        self.graph.add_node(node2)
        assert len(self.graph.nodes) == 1

    def test_add_edge(self):
        """测试添加边"""
        edge = GraphEdge("D001", "C001", 500.0)
        self.graph.add_edge(edge)
        assert len(self.graph.edges) == 1

    def test_add_edge_merge(self):
        """测试边的权重合并"""
        edge1 = GraphEdge("D001", "C001", 500.0, record_count=5)
        edge2 = GraphEdge("D001", "C001", 300.0, record_count=3)
        self.graph.add_edge(edge1)
        self.graph.add_edge(edge2)
        assert len(self.graph.edges) == 1
        assert self.graph.edges[0].weight == 800.0
        assert self.graph.edges[0].record_count == 8

    def test_get_dept_nodes(self):
        """测试获取科室节点"""
        self.graph.add_node(GraphNode("D001", NodeType.DEPARTMENT, "心内科"))
        self.graph.add_node(GraphNode("D002", NodeType.DEPARTMENT, "呼吸内科"))
        self.graph.add_node(GraphNode("C001", NodeType.CHARGE_ITEM, "心电图"))
        depts = self.graph.get_dept_nodes()
        assert len(depts) == 2

    def test_get_charge_item_nodes(self):
        """测试获取收费项目节点"""
        self.graph.add_node(GraphNode("D001", NodeType.DEPARTMENT, "心内科"))
        self.graph.add_node(GraphNode("C001", NodeType.CHARGE_ITEM, "心电图"))
        self.graph.add_node(GraphNode("C002", NodeType.CHARGE_ITEM, "心脏彩超"))
        items = self.graph.get_charge_item_nodes()
        assert len(items) == 2

    def test_get_statistics(self):
        """测试图统计"""
        self.graph.add_node(GraphNode("D001", NodeType.DEPARTMENT, "心内科"))
        self.graph.add_node(GraphNode("D002", NodeType.DEPARTMENT, "呼吸内科"))
        self.graph.add_node(GraphNode("C001", NodeType.CHARGE_ITEM, "心电图"))
        self.graph.add_node(GraphNode("C002", NodeType.CHARGE_ITEM, "胸片"))
        self.graph.add_edge(GraphEdge("D001", "C001", 500.0))
        self.graph.add_edge(GraphEdge("D001", "C002", 300.0))
        self.graph.add_edge(GraphEdge("D002", "C001", 200.0))

        stats = self.graph.get_statistics()
        assert stats["dept_count"] == 2
        assert stats["charge_item_count"] == 2
        assert stats["edge_count"] == 3
        assert stats["total_amount"] == 1000.0

    def test_to_dict_and_from_dict(self):
        """测试图序列化/反序列化"""
        self.graph.add_node(GraphNode("D001", NodeType.DEPARTMENT, "心内科"))
        self.graph.add_node(GraphNode("C001", NodeType.CHARGE_ITEM, "心电图"))
        self.graph.add_edge(GraphEdge("D001", "C001", 500.0))

        d = self.graph.to_dict()
        new_graph = BipartiteGraph.from_dict(d)

        assert len(new_graph.nodes) == 2
        assert len(new_graph.edges) == 1
        assert new_graph.edges[0].weight == 500.0


class TestGraphBuilder:
    """图构建器测试"""

    def setup_method(self):
        self.builder = GraphBuilder()

    def _create_records(self):
        """创建测试记录"""
        return [
            {
                "dept_id": "D001",
                "dept_name": "心内科",
                "charge_item_id": "C001",
                "charge_item_name": "心电图检查",
                "total_amount": 500.0,
            },
            {
                "dept_id": "D001",
                "dept_name": "心内科",
                "charge_item_id": "C002",
                "charge_item_name": "心脏彩超",
                "total_amount": 800.0,
            },
            {
                "dept_id": "D002",
                "dept_name": "呼吸内科",
                "charge_item_id": "C001",
                "charge_item_name": "心电图检查",
                "total_amount": 300.0,
            },
            {
                "dept_id": "D002",
                "dept_name": "呼吸内科",
                "charge_item_id": "C003",
                "charge_item_name": "胸片",
                "total_amount": 200.0,
            },
        ]

    def test_build_from_records(self):
        """测试从记录构建图"""
        records = self._create_records()
        graph = self.builder.build_from_records(records)

        assert graph.get_statistics()["dept_count"] == 2
        assert graph.get_statistics()["charge_item_count"] == 3
        assert graph.get_statistics()["edge_count"] == 4

    def test_build_with_dept_category(self):
        """测试带科室分类的构建"""
        records = self._create_records()
        dept_category = {"D001": "内科", "D002": "内科"}
        graph = self.builder.build_from_records(records, dept_category)

        dept_nodes = graph.get_dept_nodes()
        d001 = next(n for n in dept_nodes if n.node_id == "D001")
        assert d001.category == "内科"

    def test_build_aggregates_same_edges(self):
        """测试相同边聚合"""
        records = [
            {
                "dept_id": "D001",
                "dept_name": "心内科",
                "charge_item_id": "C001",
                "charge_item_name": "心电图",
                "total_amount": 500.0,
            },
            {
                "dept_id": "D001",
                "dept_name": "心内科",
                "charge_item_id": "C001",
                "charge_item_name": "心电图",
                "total_amount": 300.0,
            },
        ]
        graph = self.builder.build_from_records(records)
        assert len(graph.edges) == 1
        assert graph.edges[0].weight == 800.0
        assert graph.edges[0].record_count == 2

    def test_save_and_load_json(self):
        """测试JSON保存和加载"""
        records = self._create_records()
        graph = self.builder.build_from_records(records)

        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False, encoding='utf-8') as f:
            temp_path = f.name

        try:
            self.builder.save(temp_path)
            new_builder = GraphBuilder()
            new_graph = new_builder.load(temp_path)

            assert new_graph.get_statistics()["dept_count"] == 2
            assert new_graph.get_statistics()["edge_count"] == 4
        finally:
            os.unlink(temp_path)

    def test_save_and_load_csv(self):
        """测试CSV保存和加载"""
        records = self._create_records()
        graph = self.builder.build_from_records(records)

        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8') as f:
            temp_path = f.name

        try:
            self.builder.save(temp_path)
            new_builder = GraphBuilder()
            new_graph = new_builder.load(temp_path)

            assert len(new_graph.edges) == 4
            for edge in new_graph.edges:
                assert isinstance(edge.weight, float)
        finally:
            os.unlink(temp_path)

    def test_get_graph(self):
        """测试获取图对象"""
        records = self._create_records()
        graph = self.builder.build_from_records(records)
        assert self.builder.get_graph() == graph


class TestBuildChargeGraphFunction:
    """便捷函数测试"""

    def test_build_charge_graph(self):
        """测试便捷函数"""
        records = [
            {
                "dept_id": "D001",
                "dept_name": "心内科",
                "charge_item_id": "C001",
                "charge_item_name": "心电图",
                "total_amount": 500.0,
            }
        ]
        graph = build_charge_graph(records)
        assert graph.get_statistics()["dept_count"] == 1
        assert graph.get_statistics()["charge_item_count"] == 1


class TestNetworkXConversion:
    """NetworkX转换测试"""

    def test_to_networkx(self):
        """测试转换为NetworkX图"""
        builder = GraphBuilder()
        records = [
            {
                "dept_id": "D001",
                "dept_name": "心内科",
                "charge_item_id": "C001",
                "charge_item_name": "心电图",
                "total_amount": 500.0,
            }
        ]
        graph = builder.build_from_records(records)
        nx_graph = graph.to_networkx()

        assert "D001" in nx_graph.nodes
        assert "C001" in nx_graph.nodes
        assert nx_graph.has_edge("D001", "C001")

    def test_from_networkx(self):
        """测试从NetworkX图转换"""
        import networkx as nx

        nx_graph = nx.Graph()
        nx_graph.add_node("D001", node_type="department", name="心内科")
        nx_graph.add_node("C001", node_type="charge_item", name="心电图")
        nx_graph.add_edge("D001", "C001", weight=500.0, record_count=1)

        graph = BipartiteGraph.from_networkx(nx_graph)

        assert graph.get_statistics()["dept_count"] == 1
        assert graph.get_statistics()["charge_item_count"] == 1
        assert graph.get_statistics()["edge_count"] == 1