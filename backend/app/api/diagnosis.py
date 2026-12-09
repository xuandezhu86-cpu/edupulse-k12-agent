"""API routes for K12 mistake diagnosis, history, analytics, and sample cases."""

from __future__ import annotations

import json
import logging

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.db.database import get_db
from app.db.models import DiagnosisRecord, VariantQuestion
from app.schemas.diagnosis import (
    DiagnosisHistoryItem,
    DiagnosisRequest,
    DiagnosisResponse,
    ErrorTypeStatItem,
    KnowledgePointStatItem,
    KnowledgeStatsResponse,
    RagSourceItem,
    SampleQuestionItem,
    VariantQuestionItem,
)
from app.services.agent_workflow import AgentWorkflow, get_agent_workflow
from app.services.llm_client import (
    LLMConfigurationError,
    LLMServiceError,
    LLMValidationError,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["diagnosis"])

BUILTIN_SAMPLES: list[SampleQuestionItem] = [
    SampleQuestionItem(
        id="sample-math-linear-eq",
        title="初一数学 · 一元一次方程去分母陷阱",
        subject="数学",
        grade="初一",
        question_text=r"解方程：$\frac{2x - 1}{3} - \frac{x + 2}{2} = 1$",
        student_answer=r"去分母得 $2(2x - 1) - 3x + 6 = 1$，解得 $x = -3$",
        tag="公式误用 / 去分母漏乘与变号",
    ),
    SampleQuestionItem(
        id="sample-math-sqrt",
        title="初二数学 · 算术平方根双重开方误区",
        subject="数学",
        grade="初二",
        question_text=r"求 $\sqrt{16}$ 的平方根，并化简 $\sqrt{(-5)^2}$。",
        student_answer=r"$\sqrt{16}$ 的平方根是 $\pm 4$；$\sqrt{(-5)^2} = -5$",
        tag="概念混淆 / 平方根与算术平方根",
    ),
    SampleQuestionItem(
        id="sample-physics-power",
        title="初三物理 · 串联电路灯泡实际亮度对比",
        subject="物理",
        grade="初三",
        question_text=(
            r"将标有“$220\text{V}\ 100\text{W}$”的甲灯与标有“$220\text{V}\ 40\text{W}$”的乙灯"
            r"串联接入 $220\text{V}$ 电路中（忽略灯丝电阻随温度变化），哪盏灯更亮？请说明理由。"
        ),
        student_answer=r"甲灯更亮，因为甲灯的额定功率 $100\text{W} > 40\text{W}$，所以功率更大更亮。",
        tag="概念混淆 / 额定功率与实际功率",
    ),
]


def _parse_rag_sources(raw_json: str) -> list[RagSourceItem]:
    """Safely deserialize stored RAG source JSON into typed RagSourceItem objects."""
    try:
        data = json.loads(raw_json or "[]")
        if not isinstance(data, list):
            return []
        return [RagSourceItem.model_validate(item) for item in data]
    except Exception:
        return []


def _get_workflow_dep() -> AgentWorkflow:
    return get_agent_workflow()


@router.post(
    "/diagnose",
    response_model=DiagnosisResponse,
    summary="执行三步错题智能诊断并落库",
)
async def diagnose_mistake(
    payload: DiagnosisRequest,
    db: Session = Depends(get_db),
    workflow: AgentWorkflow = Depends(_get_workflow_dep),
) -> DiagnosisResponse:
    """Run RAG -> Structured Diagnosis -> 2 Tiered Variants workflow and persist to SQLite."""
    try:
        result = await workflow.run(payload)
    except LLMConfigurationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except (LLMValidationError, LLMServiceError) as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc

    agent_out = result.agent_output
    record = DiagnosisRecord(
        subject=payload.subject,
        grade=payload.grade,
        question_text=payload.question_text,
        student_answer=payload.student_answer,
        knowledge_point=agent_out.knowledge_point,
        error_type=agent_out.error_type,
        diagnosis_summary=agent_out.diagnosis_summary,
        guiding_hint=agent_out.guiding_hint,
        rag_sources_json=json.dumps(
            [item.model_dump() for item in result.rag_sources],
            ensure_ascii=False,
        ),
        variants=[
            VariantQuestion(
                difficulty=v.difficulty,
                question_content=v.question_content,
                answer=v.answer,
                analysis=v.analysis,
            )
            for v in agent_out.variants
        ],
    )
    db.add(record)
    db.commit()
    db.refresh(record)

    return DiagnosisResponse(
        record_id=record.id,
        knowledge_point=record.knowledge_point,
        error_type=agent_out.error_type,
        diagnosis_summary=record.diagnosis_summary,
        guiding_hint=record.guiding_hint,
        variants=agent_out.variants,
        rag_sources=result.rag_sources,
        workflow_steps=result.workflow_steps,
        created_at=record.created_at,
    )


@router.get(
    "/history",
    response_model=list[DiagnosisHistoryItem],
    summary="获取历史错题诊断记录列表",
)
def get_diagnosis_history(
    subject: str | None = Query(default=None, description="可选学科筛选"),
    limit: int = Query(default=50, ge=1, le=200, description="返回最大条数"),
    db: Session = Depends(get_db),
) -> list[DiagnosisHistoryItem]:
    """Return recent mistake diagnosis records with their generated variants and RAG sources."""
    stmt = (
        select(DiagnosisRecord)
        .options(selectinload(DiagnosisRecord.variants))
        .order_by(DiagnosisRecord.created_at.desc(), DiagnosisRecord.id.desc())
        .limit(limit)
    )
    if subject and subject.strip():
        stmt = stmt.where(DiagnosisRecord.subject == subject.strip())

    records = db.scalars(stmt).all()
    items: list[DiagnosisHistoryItem] = []
    for rec in records:
        items.append(
            DiagnosisHistoryItem(
                record_id=rec.id,
                subject=rec.subject,
                grade=rec.grade,
                question_text=rec.question_text,
                student_answer=rec.student_answer,
                knowledge_point=rec.knowledge_point,
                error_type=rec.error_type,  # type: ignore[arg-type]
                diagnosis_summary=rec.diagnosis_summary,
                guiding_hint=rec.guiding_hint,
                rag_sources=_parse_rag_sources(rec.rag_sources_json),
                variants=[
                    VariantQuestionItem(
                        difficulty=v.difficulty,  # type: ignore[arg-type]
                        question_content=v.question_content,
                        answer=v.answer,
                        analysis=v.analysis,
                    )
                    for v in rec.variants
                ],
                created_at=rec.created_at,
            )
        )
    return items


@router.get(
    "/stats",
    response_model=KnowledgeStatsResponse,
    summary="获取学情聚合统计数据（适配 ECharts）",
)
def get_learning_stats(db: Session = Depends(get_db)) -> KnowledgeStatsResponse:
    """Aggregate total mistakes, knowledge point frequency, and error type distribution."""
    total_records = db.scalar(select(func.count(DiagnosisRecord.id))) or 0

    kp_rows = db.execute(
        select(
            DiagnosisRecord.knowledge_point,
            func.count(DiagnosisRecord.id).label("cnt"),
        )
        .group_by(DiagnosisRecord.knowledge_point)
        .order_by(func.count(DiagnosisRecord.id).desc())
    ).all()

    et_rows = db.execute(
        select(
            DiagnosisRecord.error_type,
            func.count(DiagnosisRecord.id).label("cnt"),
        )
        .group_by(DiagnosisRecord.error_type)
        .order_by(func.count(DiagnosisRecord.id).desc())
    ).all()

    return KnowledgeStatsResponse(
        total_records=int(total_records),
        knowledge_point_stats=[
            KnowledgePointStatItem(knowledge_point=row[0], count=int(row[1]))
            for row in kp_rows
        ],
        error_type_stats=[
            ErrorTypeStatItem(error_type=row[0], count=int(row[1]))
            for row in et_rows
        ],
    )


@router.get(
    "/samples",
    response_model=list[SampleQuestionItem],
    summary="获取 3 组内置典型 K12 错题示例",
)
def get_sample_questions() -> list[SampleQuestionItem]:
    """Return 3 built-in typical junior high math & physics mistake samples."""
    return BUILTIN_SAMPLES
