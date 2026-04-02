"""
LLM归因报告生成器
调用大语言模型生成可读性高的归因分析报告
"""

import os
import json
import re
from typing import List, Dict, Any, Optional
from dataclasses import dataclass, field
from pathlib import Path

from .anomaly_classifier import Anomaly, AnomalyType, AnomalyLevel, AnomalyClassifier


LLM_PROVIDER_OPENAI = "openai"
LLM_PROVIDER_ANTHROPIC = "anthropic"
LLM_PROVIDER_DUMMY = "dummy"


@dataclass
class LLMConfig:
    """LLM配置"""
    provider: str = LLM_PROVIDER_DUMMY
    api_key: Optional[str] = None
    model: str = "gpt-4"
    base_url: Optional[str] = None
    max_tokens: int = 2048
    temperature: float = 0.3

    @classmethod
    def from_env(cls) -> "LLMConfig":
        """从环境变量加载配置"""
        provider = os.getenv("LLM_PROVIDER", LLM_PROVIDER_DUMMY)

        # 兼容旧的API_KEY变量
        api_key = os.getenv("OPENAI_API_KEY") or os.getenv("ANTHROPIC_API_KEY")

        # provider特定API_KEY
        if provider == LLM_PROVIDER_OPENAI:
            api_key = api_key or os.getenv("OPENAI_API_KEY")
        elif provider == LLM_PROVIDER_ANTHROPIC:
            api_key = api_key or os.getenv("ANTHROPIC_API_KEY")

        return cls(
            provider=provider,
            api_key=api_key,
            model=os.getenv("LLM_MODEL", "gpt-4"),
            base_url=os.getenv("LLM_BASE_URL"),
            max_tokens=int(os.getenv("LLM_MAX_TOKENS", "2048")),
            temperature=float(os.getenv("LLM_TEMPERATURE", "0.3")),
        )

    def is_configured(self) -> bool:
        """检查是否已配置有效的API密钥"""
        return bool(self.api_key and self.provider != LLM_PROVIDER_DUMMY)


@dataclass
class AttributionReport:
    """归因报告"""
    anomaly_id: str
    summary: str
    possible_reasons: List[str] = field(default_factory=list)
    investigation_suggestions: List[str] = field(default_factory=list)
    risk_explanation: str = ""
    raw_response: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "anomaly_id": self.anomaly_id,
            "summary": self.summary,
            "possible_reasons": self.possible_reasons,
            "investigation_suggestions": self.investigation_suggestions,
            "risk_explanation": self.risk_explanation,
        }


class BaseLLMClient:
    """LLM客户端基类"""

    def __init__(self, config: LLMConfig):
        self.config = config

    def generate(self, prompt: str) -> str:
        """生成文本"""
        raise NotImplementedError


class DummyLLMClient(BaseLLMClient):
    """Dummy LLM客户端，用于测试或无API密钥时"""

    def generate(self, prompt: str) -> str:
        """返回模拟的归因报告"""
        # 简单解析prompt中的关键信息
        anomaly_match = re.search(r"异常ID[：:]\s*(\S+)", prompt)
        amount_match = re.search(r"总金额[：:]\s*([\d.]+)", prompt)
        depts_match = re.search(r"涉及科室[：:]\s*(.+?)(?:\n|$)", prompt)
        ratio_match = re.search(r"对冲比率[：:]\s*([\d.]+)", prompt)

        anomaly_id = anomaly_match.group(1) if anomaly_match else "未知"
        amount = float(amount_match.group(1)) if amount_match else 0
        depts = depts_match.group(1).strip() if depts_match else "未知"
        ratio = float(ratio_match.group(1)) if ratio_match else 0

        # 根据金额和对冲比率生成模拟报告
        if ratio >= 0.9:
            level = "极高风险"
            summary = f"检测到异常ID {anomaly_id}，涉及科室 {depts}，金额达 ¥{amount:,.2f}，对冲比率{ratio:.1%}，属于极高风险疑似欺诈模式。"
        elif ratio >= 0.6:
            level = "高风险"
            summary = f"检测到异常ID {anomaly_id}，涉及科室 {depts}，金额 ¥{amount:,.2f}，对冲比率{ratio:.1%}，建议进一步核查。"
        else:
            level = "中低风险"
            summary = f"检测到异常ID {anomaly_id}，涉及科室 {depts}，金额 ¥{amount:,.2f}，对冲比率{ratio:.1%}，建议关注。"

        return json.dumps({
            "anomaly_id": anomaly_id,
            "summary": summary,
            "possible_reasons": [
                "系统录入错误可能导致科室与收费项目不匹配",
                "绩效核算压力可能促使部分科室进行收费调整",
                "多科室会诊时收费归属可能产生分歧",
            ],
            "investigation_suggestions": [
                "调取原始医嘱记录核对科室归属",
                "核查相关人员绩效明细",
                "查询医保结算记录比对",
            ],
            "risk_explanation": f"该模式{level}，建议优先核查。"
        }, ensure_ascii=False)


class OpenAIClient(BaseLLMClient):
    """OpenAI API客户端"""

    def generate(self, prompt: str) -> str:
        """调用OpenAI API生成文本"""
        import openai

        client_kwargs = {"api_key": self.config.api_key}
        if self.config.base_url:
            client_kwargs["base_url"] = self.config.base_url

        client = openai.OpenAI(**client_kwargs)

        response = client.chat.completions.create(
            model=self.config.model,
            messages=[
                {"role": "system", "content": "你是一位医院财务审计专家，擅长分析收费异常模式并给出归因解释。"},
                {"role": "user", "content": prompt}
            ],
            max_tokens=self.config.max_tokens,
            temperature=self.config.temperature,
        )

        return response.choices[0].message.content


class AnthropicClient(BaseLLMClient):
    """Anthropic Claude API客户端"""

    def generate(self, prompt: str) -> str:
        """调用Anthropic API生成文本"""
        import anthropic

        client_kwargs = {"api_key": self.config.api_key}
        if self.config.base_url:
            client_kwargs["base_url"] = self.config.base_url

        client = anthropic.Anthropic(**client_kwargs)

        response = client.messages.create(
            model=self.config.model,
            max_tokens=self.config.max_tokens,
            temperature=self.config.temperature,
            system="你是一位医院财务审计专家，擅长分析收费异常模式并给出归因解释。",
            messages=[
                {"role": "user", "content": prompt}
            ]
        )

        return response.content[0].text


class LLMReporter:
    """LLM归因报告生成器"""

    def __init__(
        self,
        anomalies: List[Anomaly],
        config: Optional[LLMConfig] = None
    ):
        """
        初始化LLM报告生成器

        Args:
            anomalies: 异常列表
            config: LLM配置
        """
        self.anomalies = anomalies
        self.config = config or LLMConfig.from_env()
        self.client = self._create_client()
        self.reports: Dict[str, AttributionReport] = {}

    def _create_client(self) -> BaseLLMClient:
        """创建LLM客户端"""
        if self.config.provider == LLM_PROVIDER_OPENAI:
            return OpenAIClient(self.config)
        elif self.config.provider == LLM_PROVIDER_ANTHROPIC:
            return AnthropicClient(self.config)
        else:
            return DummyLLMClient(self.config)

    def _build_prompt(self, anomaly: Anomaly) -> str:
        """构建归因分析提示词"""
        dept_str = "、".join(anomaly.involved_depts) if anomaly.involved_depts else "未知"
        item_str = "、".join(anomaly.involved_items) if anomaly.involved_items else "未知"
        reasons_str = "\n".join(f"- {r}" for r in anomaly.classification_reasons) if anomaly.classification_reasons else "无"
        risk_str = "\n".join(f"- {r}" for r in anomaly.risk_factors) if anomaly.risk_factors else "无"

        return f"""请分析以下HIS收费异常模式，给出归因解释和调查建议。

## 异常基本信息
异常ID：{anomaly.anomaly_id}
异常类型：{anomaly.anomaly_type.value}
风险等级：{anomaly.anomaly_level.value}

## 资金流环信息
涉及科室：{dept_str}
涉及收费项目：{item_str}
环长度：{anomaly.cycle.cycle_length}
总金额：{anomaly.cycle.total_amount:.2f}
净金额：{anomaly.cycle.net_amount:.2f}
对冲比率：{anomaly.cycle.hedge_ratio:.4f}
风险评分：{anomaly.cycle.hedge_score:.2f}

## 分类依据
{reasons_str}

## 风险因素
{risk_str}

## 输出要求
请以JSON格式输出，包含以下字段：
{{
    "anomaly_id": "异常ID",
    "summary": "简明总结（100字以内）",
    "possible_reasons": ["可能原因1", "可能原因2", "可能原因3"],
    "investigation_suggestions": ["调查建议1", "调查建议2"],
    "risk_explanation": "风险说明"
}}

请只输出JSON，不要有其他内容。"""

    def generate_report(self, anomaly: Anomaly) -> AttributionReport:
        """
        为单个异常生成归因报告

        Args:
            anomaly: 异常对象

        Returns:
            归因报告
        """
        if not self.client:
            raise ValueError("LLM客户端未初始化")

        prompt = self._build_prompt(anomaly)

        try:
            response = self.client.generate(prompt)
            report = self._parse_response(anomaly.anomaly_id, response)
        except Exception as e:
            # 如果LLM调用失败，使用fallback
            report = self._generate_fallback_report(anomaly, str(e))

        self.reports[anomaly.anomaly_id] = report
        return report

    def _parse_response(
        self, anomaly_id: str, response: str
    ) -> AttributionReport:
        """解析LLM响应"""
        # 尝试提取JSON
        json_match = re.search(r'\{[\s\S]*\}', response)
        if json_match:
            try:
                data = json.loads(json_match.group())
                return AttributionReport(
                    anomaly_id=data.get("anomaly_id", anomaly_id),
                    summary=data.get("summary", ""),
                    possible_reasons=data.get("possible_reasons", []),
                    investigation_suggestions=data.get("investigation_suggestions", []),
                    risk_explanation=data.get("risk_explanation", ""),
                    raw_response=response,
                )
            except json.JSONDecodeError:
                pass

        # JSON解析失败，尝试从文本提取
        return AttributionReport(
            anomaly_id=anomaly_id,
            summary=response[:200] if response else "分析生成失败",
            possible_reasons=["无法解析LLM响应"],
            investigation_suggestions=["请人工核查"],
            risk_explanation="归因分析生成失败，请人工分析",
            raw_response=response,
        )

    def _generate_fallback_report(
        self, anomaly: Anomaly, error: str
    ) -> AttributionReport:
        """生成降级报告（当LLM调用失败时）"""
        dept_str = "、".join(anomaly.involved_depts) if anomaly.involved_depts else "未知"
        amount = anomaly.cycle.total_amount
        ratio = anomaly.cycle.hedge_ratio

        summary = f"异常{anomaly.anomaly_id}涉及科室{dept_str}，金额¥{amount:,.2f}，对冲比率{ratio:.1%}"

        return AttributionReport(
            anomaly_id=anomaly.anomaly_id,
            summary=summary,
            possible_reasons=[
                "系统录入错误可能导致科室与收费项目不匹配",
                "绩效核算压力可能促使部分科室进行收费调整",
                "多科室会诊时收费归属可能产生分歧",
            ],
            investigation_suggestions=[
                "调取原始医嘱记录核对科室归属",
                "核查相关人员绩效明细",
                "查询医保结算记录比对",
            ],
            risk_explanation=f"LLM调用失败({error})，请人工分析",
        )

    def generate_all_reports(
        self,
        max_anomalies: int = 50,
        skip_levels: Optional[List[AnomalyLevel]] = None
    ) -> Dict[str, AttributionReport]:
        """
        为所有异常生成归因报告

        Args:
            max_anomalies: 最大处理数量
            skip_levels: 跳过的风险等级

        Returns:
            归因报告字典
        """
        skip_levels = skip_levels or []
        filtered = [
            a for a in self.anomalies
            if a.anomaly_level not in skip_levels
        ][:max_anomalies]

        for anomaly in filtered:
            self.generate_report(anomaly)

        return self.reports

    def get_batch_summary(self) -> Dict[str, Any]:
        """获取批量归因汇总"""
        if not self.reports:
            return {"total": 0, "reports": []}

        return {
            "total": len(self.reports),
            "reports": [r.to_dict() for r in self.reports.values()],
            "config": {
                "provider": self.config.provider,
                "model": self.config.model,
                "is_dummy": self.config.provider == LLM_PROVIDER_DUMMY,
            }
        }

    def export_reports(self, output_path: str) -> None:
        """导出报告到JSON文件"""
        data = self.get_batch_summary()
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)


def generate_attribution_reports(
    anomalies: List[Anomaly],
    config: Optional[LLMConfig] = None,
    output_path: Optional[str] = None,
) -> Dict[str, AttributionReport]:
    """
    便捷函数：为异常生成归因报告

    Args:
        anomalies: 异常列表
        config: LLM配置
        output_path: 输出文件路径

    Returns:
        归因报告字典
    """
    reporter = LLMReporter(anomalies, config)
    reports = reporter.generate_all_reports()

    if output_path:
        reporter.export_reports(output_path)

    return reports


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="LLM归因报告生成")
    parser.add_argument("--input", required=True, help="异常分析结果文件（JSON）")
    parser.add_argument("--output", help="输出文件路径")
    parser.add_argument("--max-anomalies", type=int, default=50, help="最大处理数量")

    args = parser.parse_args()

    # 加载异常数据
    with open(args.input, 'r', encoding='utf-8') as f:
        data = json.load(f)

    # 重建Anomaly对象
    from .anomaly_classifier import Anomaly, AnomalyType, AnomalyLevel, AnomalyClassifier
    from .cycle_detector import Cycle, CycleType, CycleDirection, CycleDetector
    from .graph_builder import GraphEdge

    anomalies = []
    for item in data.get("report", {}).get("critical_anomalies", []):
        if len(anomalies) >= args.max_anomalies:
            break
        # 简化处理：直接使用JSON数据构建基本信息
        pass

    # 实际使用时需要从cycle_detector重建Cycle对象
    # 这里简化处理，直接读取报告数据
    print("请使用Python API调用LLM归因报告生成器")
    print(f"配置文件示例请参考 .env.example")