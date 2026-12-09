"""Multi-step agent workflow for K12 mistake diagnosis and tiered variant generation."""

from __future__ import annotations

from dataclasses import dataclass
import time

from app.schemas.diagnosis import (
    AgentDiagnosisOutput,
    DiagnosisRequest,
    RagSourceItem,
    StepDiagnosisDraft,
    StepVariantsOutput,
    WorkflowStepItem,
)
from app.services.llm_client import LLMClient, get_llm_client
from app.services.rag_service import RagService, get_rag_service

LOW_CONFIDENCE_THRESHOLD = 0.12


@dataclass(frozen=True)
class WorkflowExecutionResult:
    """Typed output produced by the 3-step mistake diagnosis workflow."""

    agent_output: AgentDiagnosisOutput
    rag_sources: list[RagSourceItem]
    workflow_steps: list[WorkflowStepItem]


def _format_rag_context(rag_sources: list[RagSourceItem]) -> str:
    """Format retrieved curriculum snippets for prompt grounding."""
    if not rag_sources:
        return "（未命中本地课标依据：本地知识库无匹配条目，请在诊断中明确说明未命中本地课标依据，且 cited_doc_ids 返回 []。）"

    lines: list[str] = []
    for idx, src in enumerate(rag_sources, start=1):
        lines.append(
            f"[{idx}] doc_id={src.doc_id} | 标题={src.title} | 相关度={src.score:.2f}\n"
            f"内容片段：\n{src.content}"
        )
    return "\n\n".join(lines)


def _build_step2_messages(
    request: DiagnosisRequest,
    rag_sources: list[RagSourceItem],
    has_reliable_rag: bool,
) -> list[dict[str, str]]:
    rag_block = _format_rag_context(rag_sources)
    grounding_rule = (
        "请优先基于提供的本地课标知识片段进行溯源诊断，并在 cited_doc_ids 中仅填入实际引用片段的 doc_id。"
        if has_reliable_rag
        else "当前未命中高置信度本地课标依据，禁止编造任何课标条文或 doc_id；请将 cited_doc_ids 设为 []，并在 diagnosis_summary 中明确注明“未命中本地课标依据”。"
    )

    system_prompt = (
        "你是 EduPulse（智脉学诊）K12 理科教研专家与苏格拉底式诊断导师。\n"
        "你的任务是根据原题、学生错误作答以及检索到的本地课标考点，完成结构化错因诊断与启发式引导。\n"
        "严格约束：\n"
        "1. 只输出一个合法 JSON 对象，禁止 Markdown 代码块或额外解释文字。\n"
        "2. JSON 必须严格包含以下 5 个字段：\n"
        '   - "knowledge_point": string（1~30 字核心考点名称，例如 "算术平方根与平方根"）\n'
        '   - "error_type": 必须严格为以下五选一："概念混淆" | "计算失误" | "审题偏差" | "公式误用" | "思路缺失"\n'
        '   - "diagnosis_summary": string（结合题干与学生作答精准定位错因，支持 $...$ / $$...$$ LaTeX 公式）\n'
        '   - "guiding_hint": string（苏格拉底式引导提示，用提问启发学生自我纠错，不要直接泄露最终答案）\n'
        '   - "cited_doc_ids": string[]（引用的本地知识片段 doc_id 列表）\n'
        f"3. 溯源要求：{grounding_rule}\n"
        "4. JSON 字符串中的 LaTeX 公式反斜杠必须规范转义（如 \\\\frac、\\\\sqrt、\\\\times）。"
    )

    user_prompt = (
        f"【学科】{request.subject}\n"
        f"【年级】{request.grade}\n"
        f"【原题内容】\n{request.question_text}\n\n"
        f"【学生错误作答】\n{request.student_answer}\n\n"
        f"【检索到的本地课标与易错点依据】\n{rag_block}\n\n"
        "请输出 Step 2 结构化错因诊断 JSON："
    )
    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]


def _build_step3_messages(
    request: DiagnosisRequest,
    diagnosis: StepDiagnosisDraft,
    rag_sources: list[RagSourceItem],
) -> list[dict[str, str]]:
    rag_block = _format_rag_context(rag_sources)
    system_prompt = (
        "你是 EduPulse（智脉学诊）K12 变式题命题专家。\n"
        "请根据原题、诊断结论以及参考考点，设计恰好 2 道分层举一反三变式题。\n"
        "严格约束：\n"
        "1. 只输出一个合法 JSON 对象，禁止 Markdown 代码块或额外解释文字。\n"
        '2. JSON 顶层结构必须为：{"variants": [题1, 题2]}，数组长度必须严格为 2。\n'
        "3. 第 1 题 difficulty 必须为 \"基础巩固\"（紧扣同一考点与易错点，数值或问法更直观，帮助纠偏）；\n"
        "   第 2 题 difficulty 必须为 \"能力提升\"（在同考点上增加条件变式、逆向设问或综合应用，检验迁移能力）。\n"
        "4. 每道题必须包含：\n"
        '   - "difficulty": "基础巩固" | "能力提升"\n'
        '   - "question_content": string（完整题干，公式使用标准 LaTeX $...$）\n'
        '   - "answer": string（标准答案）\n'
        '   - "analysis": string（分步清晰解析，指出防踩坑关键点）\n'
        "5. JSON 字符串中的 LaTeX 公式反斜杠必须规范转义（如 \\\\frac、\\\\sqrt、\\\\times）。"
    )

    user_prompt = (
        f"【学科与年级】{request.subject} · {request.grade}\n"
        f"【原题】\n{request.question_text}\n\n"
        f"【学生原错误作答】{request.student_answer}\n"
        f"【诊断核心考点】{diagnosis.knowledge_point}\n"
        f"【错因类型】{diagnosis.error_type}\n"
        f"【错因分析】{diagnosis.diagnosis_summary}\n\n"
        f"【参考课标依据】\n{rag_block}\n\n"
        "请生成 2 道分层变式题 JSON："
    )
    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]


class AgentWorkflow:
    """Orchestrates the 3-step RAG -> Diagnosis -> Tiered Variants workflow."""

    def __init__(
        self,
        rag_service: RagService | None = None,
        llm_client: LLMClient | None = None,
    ) -> None:
        self.rag_service = rag_service or get_rag_service()
        self.llm_client = llm_client or get_llm_client()

    async def run(self, request: DiagnosisRequest) -> WorkflowExecutionResult:
        """Execute Step 1 (RAG), Step 2 (Diagnosis), and Step 3 (2 Tiered Variants)."""
        workflow_steps: list[WorkflowStepItem] = []

        # Step 1: Retrieve Top-3 curriculum knowledge chunks from ChromaDB
        t1 = time.perf_counter()
        query_text = (
            f"{request.grade} {request.subject} {request.question_text} "
            f"错误作答 {request.student_answer}"
        )
        rag_sources = self.rag_service.retrieve(
            query=query_text,
            subject=request.subject,
            top_k=3,
        )
        reliable_sources = [s for s in rag_sources if s.score >= LOW_CONFIDENCE_THRESHOLD]
        has_reliable_rag = len(reliable_sources) > 0
        if not has_reliable_rag:
            rag_sources = []

        d1 = int((time.perf_counter() - t1) * 1000)
        workflow_steps.append(
            WorkflowStepItem(
                step_name="检索课标考点",
                status="completed",
                duration_ms=d1,
                detail=(
                    f"命中 {len(rag_sources)} 条本地课标依据（{self.rag_service.embedding_backend}）"
                    if rag_sources
                    else "未命中高置信度本地课标依据"
                ),
            )
        )

        # Step 2: Structured mistake diagnosis & Socratic guiding hint (max 1 retry)
        t2 = time.perf_counter()
        step2_messages = _build_step2_messages(request, rag_sources, has_reliable_rag)
        try:
            diagnosis_draft = await self.llm_client.generate_structured(
                step2_messages,
                StepDiagnosisDraft,
                max_retries=1,
                temperature=0.2,
            )
        except Exception as exc:
            d2 = int((time.perf_counter() - t2) * 1000)
            workflow_steps.append(
                WorkflowStepItem(
                    step_name="结构化错因诊断与引导提示",
                    status="failed",
                    duration_ms=d2,
                    detail=str(exc),
                )
            )
            raise

        valid_doc_ids = {item.doc_id for item in rag_sources}
        filtered_citations = [
            doc_id for doc_id in diagnosis_draft.cited_doc_ids if doc_id in valid_doc_ids
        ]
        if not filtered_citations and rag_sources:
            filtered_citations = [rag_sources[0].doc_id]

        d2 = int((time.perf_counter() - t2) * 1000)
        workflow_steps.append(
            WorkflowStepItem(
                step_name="结构化错因诊断与引导提示",
                status="completed",
                duration_ms=d2,
                detail=f"定位考点：{diagnosis_draft.knowledge_point}（{diagnosis_draft.error_type}）",
            )
        )

        # Step 3: Generate 2 tiered variant questions (max 1 retry)
        t3 = time.perf_counter()
        step3_messages = _build_step3_messages(request, diagnosis_draft, rag_sources)
        try:
            variants_output = await self.llm_client.generate_structured(
                step3_messages,
                StepVariantsOutput,
                max_retries=1,
                temperature=0.35,
            )
        except Exception as exc:
            d3 = int((time.perf_counter() - t3) * 1000)
            workflow_steps.append(
                WorkflowStepItem(
                    step_name="生成分层变式题",
                    status="failed",
                    duration_ms=d3,
                    detail=str(exc),
                )
            )
            raise

        d3 = int((time.perf_counter() - t3) * 1000)
        workflow_steps.append(
            WorkflowStepItem(
                step_name="生成分层变式题",
                status="completed",
                duration_ms=d3,
                detail=f"生成 {len(variants_output.variants)} 道分层变式训练题",
            )
        )

        agent_output = AgentDiagnosisOutput(
            knowledge_point=diagnosis_draft.knowledge_point,
            error_type=diagnosis_draft.error_type,
            diagnosis_summary=diagnosis_draft.diagnosis_summary,
            guiding_hint=diagnosis_draft.guiding_hint,
            variants=variants_output.variants,
            cited_doc_ids=filtered_citations,
        )

        return WorkflowExecutionResult(
            agent_output=agent_output,
            rag_sources=rag_sources,
            workflow_steps=workflow_steps,
        )


def get_agent_workflow() -> AgentWorkflow:
    """Return a default AgentWorkflow instance."""
    return AgentWorkflow()
