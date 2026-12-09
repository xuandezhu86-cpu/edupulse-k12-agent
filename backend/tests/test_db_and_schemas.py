"""Verification tests for SQLite schema initialization and Pydantic v2 contracts."""

import json
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import inspect, select
from sqlalchemy.orm import sessionmaker

from app.db.database import Base, create_sqlite_engine, init_db, resolve_sqlite_path
from app.db.models import DiagnosisRecord, VariantQuestion
from app.main import app
from app.schemas.diagnosis import (
    AgentDiagnosisOutput,
    DiagnosisRequest,
    DiagnosisResponse,
    ErrorTypeStatItem,
    KnowledgePointStatItem,
    KnowledgeStatsResponse,
    RagSourceItem,
    VariantQuestionItem,
    WorkflowStepItem,
)


class TestDatabaseAndSchemas(unittest.TestCase):
    """Verify SQLite table creation, ORM cascade, and Pydantic v2 models."""

    def test_init_db_and_cascade(self) -> None:
        init_db()
        default_db = resolve_sqlite_path("./data/edupulse.db")
        self.assertTrue(default_db.exists(), "Default SQLite database file should exist after init_db()")

        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_db = Path(tmp_dir) / "test_edupulse.db"
            test_engine = create_sqlite_engine(str(tmp_db))
            init_db(target_engine=test_engine)

            inspector = inspect(test_engine)
            tables = set(inspector.get_table_names())
            self.assertEqual(tables, {"diagnosis_records", "variant_questions"})

            diag_cols = {col["name"] for col in inspector.get_columns("diagnosis_records")}
            self.assertEqual(
                diag_cols,
                {
                    "id",
                    "subject",
                    "grade",
                    "question_text",
                    "student_answer",
                    "knowledge_point",
                    "error_type",
                    "diagnosis_summary",
                    "guiding_hint",
                    "rag_sources_json",
                    "created_at",
                },
            )

            var_cols = {col["name"] for col in inspector.get_columns("variant_questions")}
            self.assertEqual(
                var_cols,
                {
                    "id",
                    "record_id",
                    "difficulty",
                    "question_content",
                    "answer",
                    "analysis",
                    "created_at",
                },
            )

            Session = sessionmaker(bind=test_engine, autoflush=False, autocommit=False)
            with Session() as session:
                record = DiagnosisRecord(
                    subject="数学",
                    grade="初二",
                    question_text=r"解方程：$\frac{x}{2} + 1 = 3$",
                    student_answer="x = 2",
                    knowledge_point="一元一次方程的解法",
                    error_type="计算失误",
                    diagnosis_summary="移项后未正确乘以分母 2。",
                    guiding_hint="先想一想等式两边同时减去 1 后，左边还剩什么？",
                    rag_sources_json=json.dumps(
                        [{"doc_id": "math-g8-01", "title": "一元一次方程", "content": "等式性质"}],
                        ensure_ascii=False,
                    ),
                    variants=[
                        VariantQuestion(
                            difficulty="基础巩固",
                            question_content=r"解方程：$\frac{x}{3} - 1 = 2$",
                            answer="x = 9",
                            analysis=r"移项得 $\frac{x}{3} = 3$，两边同乘 3 得 $x = 9$。",
                        )
                    ],
                )
                session.add(record)
                session.commit()
                record_id = record.id

                saved_variants = session.scalars(
                    select(VariantQuestion).where(VariantQuestion.record_id == record_id)
                ).all()
                self.assertEqual(len(saved_variants), 1)

                session.delete(record)
                session.commit()

                remaining_variants = session.scalars(
                    select(VariantQuestion).where(VariantQuestion.record_id == record_id)
                ).all()
                self.assertEqual(remaining_variants, [])

            Base.metadata.drop_all(bind=test_engine)
            test_engine.dispose()

    def test_pydantic_contracts(self) -> None:
        req = DiagnosisRequest(
            subject=" 数学 ",
            grade=" 初二 ",
            question_text=r"计算 $\sqrt{16}$ 的值",
            student_answer="±4",
        )
        self.assertEqual(req.subject, "数学")
        self.assertEqual(req.grade, "初二")

        with self.assertRaises(ValidationError):
            DiagnosisRequest(
                subject="数学",
                grade="初二",
                question_text="   ",
                student_answer="4",
            )

        rag_item = RagSourceItem(
            doc_id="math-g8-sqrt-01",
            title="算术平方根的定义",
            content="正数 a 的正的平方根叫做 a 的算术平方根。",
            score=0.92,
        )
        variant = VariantQuestionItem(
            difficulty="基础巩固",
            question_content=r"求 $\sqrt{25}$ 的值。",
            answer="5",
            analysis=r"$\sqrt{25}$ 表示 25 的算术平方根，结果为 5。",
        )
        agent_out = AgentDiagnosisOutput(
            knowledge_point="算术平方根",
            error_type="概念混淆",
            diagnosis_summary="混淆了平方根与算术平方根的概念。",
            guiding_hint="注意根号前没有正负号时，它表示的是哪一种平方根？",
            variants=[variant],
            cited_doc_ids=[rag_item.doc_id],
        )

        with self.assertRaises(ValidationError):
            AgentDiagnosisOutput(
                knowledge_point="算术平方根",
                error_type="未知错误",  # type: ignore[arg-type]
                diagnosis_summary="测试",
                guiding_hint="提示",
                variants=[variant],
            )

        resp = DiagnosisResponse(
            record_id=1,
            knowledge_point=agent_out.knowledge_point,
            error_type=agent_out.error_type,
            diagnosis_summary=agent_out.diagnosis_summary,
            guiding_hint=agent_out.guiding_hint,
            variants=agent_out.variants,
            rag_sources=[rag_item],
            workflow_steps=[
                WorkflowStepItem(
                    step_name="rag_retrieve",
                    status="completed",
                    duration_ms=42,
                    detail="命中 1 条课标依据",
                )
            ],
        )
        self.assertEqual(resp.record_id, 1)

        stats = KnowledgeStatsResponse(
            total_records=3,
            knowledge_point_stats=[KnowledgePointStatItem(knowledge_point="算术平方根", count=2)],
            error_type_stats=[ErrorTypeStatItem(error_type="概念混淆", count=2)],
        )
        self.assertEqual(stats.total_records, 3)

    def test_fastapi_lifespan_and_health(self) -> None:
        with TestClient(app) as client:
            resp = client.get("/health")
            self.assertEqual(resp.status_code, 200)
            self.assertEqual(resp.json(), {"status": "ok", "service": "edupulse-backend"})


if __name__ == "__main__":
    unittest.main()
