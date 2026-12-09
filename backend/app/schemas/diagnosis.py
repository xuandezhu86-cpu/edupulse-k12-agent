"""Pydantic v2 contracts for mistake diagnosis, RAG citations, and analytics."""

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

ErrorType = Literal["概念混淆", "计算失误", "审题偏差", "公式误用", "思路缺失"]
DifficultyLevel = Literal["基础巩固", "能力提升"]
StepStatus = Literal["pending", "running", "completed", "failed", "skipped"]


def _strip_required_text(value: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("字段内容不能为空白字符")
    return cleaned


class DiagnosisRequest(BaseModel):
    """Request payload submitted by teacher/student for mistake diagnosis."""

    model_config = ConfigDict(str_strip_whitespace=True)

    subject: str = Field(..., min_length=1, max_length=32, description="学科，如 数学 / 物理 / 英语")
    grade: str = Field(..., min_length=1, max_length=32, description="年级，如 初二 / 高一")
    question_text: str = Field(..., min_length=1, max_length=5000, description="原题文本，支持含 LaTeX 公式")
    student_answer: str = Field(..., min_length=1, max_length=2000, description="学生错误作答")

    @field_validator("subject", "grade", "question_text", "student_answer")
    @classmethod
    def validate_non_blank(cls, value: str) -> str:
        return _strip_required_text(value)


class RagSourceItem(BaseModel):
    """Retrieved local curriculum/knowledge chunk for RAG traceability."""

    doc_id: str = Field(..., min_length=1, description="课标知识库片段 ID")
    title: str = Field(..., min_length=1, description="课标章节或考点标题")
    content: str = Field(..., min_length=1, description="命中的原文摘要")
    score: float = Field(..., ge=0.0, le=1.0, description="相关性得分（0~1）")


class VariantQuestionItem(BaseModel):
    """Structured variant question generated for targeted practice."""

    difficulty: DifficultyLevel = Field(..., description="难度：基础巩固 / 能力提升")
    question_content: str = Field(..., min_length=1, description="变式题干，支持 LaTeX")
    answer: str = Field(..., min_length=1, description="标准答案")
    analysis: str = Field(..., min_length=1, description="详细解析")


class AgentDiagnosisOutput(BaseModel):
    """Strict structured schema enforced on LLM diagnosis and variant output."""

    knowledge_point: str = Field(..., min_length=1, max_length=128, description="核心考点名称")
    error_type: ErrorType = Field(..., description="错误类型标签")
    diagnosis_summary: str = Field(..., min_length=1, description="错因深度分析")
    guiding_hint: str = Field(..., min_length=1, description="苏格拉底式引导提示")
    variants: list[VariantQuestionItem] = Field(..., min_length=1, description="举一反三变式题列表")
    cited_doc_ids: list[str] = Field(
        default_factory=list,
        description="引用的本地课标片段 doc_id 列表（无匹配时可为空）",
    )


class WorkflowStepItem(BaseModel):
    """Execution status and timing for each step in the multi-step agent workflow."""

    step_name: str = Field(..., min_length=1, description="Agent 步骤名称")
    status: StepStatus = Field(..., description="步骤状态")
    duration_ms: int = Field(default=0, ge=0, description="步骤耗时（毫秒）")
    detail: str = Field(default="", description="步骤状态补充说明")


class DiagnosisResponse(BaseModel):
    """Full diagnosis response returned to the frontend."""

    record_id: int = Field(..., ge=1, description="错题诊断主表 ID")
    knowledge_point: str = Field(..., description="核心考点名称")
    error_type: ErrorType = Field(..., description="错误类型标签")
    diagnosis_summary: str = Field(..., description="错因深度分析")
    guiding_hint: str = Field(..., description="苏格拉底式引导提示")
    variants: list[VariantQuestionItem] = Field(default_factory=list, description="变式题列表")
    rag_sources: list[RagSourceItem] = Field(default_factory=list, description="命中的课标溯源片段")
    workflow_steps: list[WorkflowStepItem] = Field(
        default_factory=list,
        description="各 Agent 步骤的耗时与状态列表",
    )
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        description="诊断记录创建时间",
    )


class KnowledgePointStatItem(BaseModel):
    """Aggregated mistake frequency for a single knowledge point."""

    knowledge_point: str = Field(..., description="核心考点名称")
    count: int = Field(..., ge=0, description="错题频次")


class ErrorTypeStatItem(BaseModel):
    """Aggregated distribution count for a single error type."""

    error_type: str = Field(..., description="错误类型标签")
    count: int = Field(..., ge=0, description="出现次数")


class KnowledgeStatsResponse(BaseModel):
    """Analytics payload for ECharts learning-dashboard visualizations."""

    total_records: int = Field(default=0, ge=0, description="累计错题诊断总数")
    knowledge_point_stats: list[KnowledgePointStatItem] = Field(
        default_factory=list,
        description="按考点统计的错题频次",
    )
    error_type_stats: list[ErrorTypeStatItem] = Field(
        default_factory=list,
        description="按错误类型统计的分布",
    )


class StepDiagnosisDraft(BaseModel):
    """Structured output produced by Step 2 (diagnosis & Socratic hint)."""

    knowledge_point: str = Field(..., min_length=1, max_length=128, description="核心考点名称")
    error_type: ErrorType = Field(..., description="错误类型标签")
    diagnosis_summary: str = Field(..., min_length=1, description="错因深度分析")
    guiding_hint: str = Field(..., min_length=1, description="苏格拉底式引导提示")
    cited_doc_ids: list[str] = Field(
        default_factory=list,
        description="引用的本地课标片段 doc_id 列表（未命中时必须为空）",
    )


class StepVariantsOutput(BaseModel):
    """Structured output produced by Step 3 (2 tiered variant questions)."""

    variants: list[VariantQuestionItem] = Field(
        ...,
        min_length=2,
        max_length=2,
        description="固定生成 2 道分层变式题（基础巩固 + 能力提升）",
    )


class DiagnosisHistoryItem(BaseModel):
    """Historical mistake diagnosis item returned by GET /api/history."""

    record_id: int = Field(..., ge=1, description="错题诊断主表 ID")
    subject: str = Field(..., description="学科")
    grade: str = Field(..., description="年级")
    question_text: str = Field(..., description="原题文本")
    student_answer: str = Field(..., description="学生错误作答")
    knowledge_point: str = Field(..., description="核心考点名称")
    error_type: ErrorType = Field(..., description="错误类型标签")
    diagnosis_summary: str = Field(..., description="错因深度分析")
    guiding_hint: str = Field(..., description="苏格拉底式引导提示")
    rag_sources: list[RagSourceItem] = Field(default_factory=list, description="命中的课标溯源片段")
    variants: list[VariantQuestionItem] = Field(default_factory=list, description="变式题列表")
    created_at: datetime = Field(..., description="诊断记录创建时间")


class SampleQuestionItem(BaseModel):
    """Built-in typical K12 mistake sample for quick frontend testing."""

    id: str = Field(..., description="示例标识")
    title: str = Field(..., description="示例名称")
    subject: str = Field(..., description="学科")
    grade: str = Field(..., description="年级")
    question_text: str = Field(..., description="示例原题（含 LaTeX 公式）")
    student_answer: str = Field(..., description="典型错误作答")
    tag: str = Field(..., description="预设考察方向")
