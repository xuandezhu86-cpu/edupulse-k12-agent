"""Tests for knowledge ingestion, RAG retrieval, LaTeX/JSON repair, 3-step workflow, and API routes."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.api.diagnosis import _get_workflow_dep
from app.db.database import Base, create_sqlite_engine, get_db, init_db
from app.main import app
from app.schemas.diagnosis import AgentDiagnosisOutput
from app.services.agent_workflow import AgentWorkflow
from app.services.llm_client import LLMClient, LLMValidationError, parse_and_validate_json
from app.services.rag_service import DEFAULT_KNOWLEDGE_DIR, RagService


class _FakeCompletions:
    """Mock async OpenAI chat completions queue."""

    def __init__(self, outputs: list[str]) -> None:
        self._outputs = list(outputs)
        self.calls: list[dict] = []

    async def create(self, **kwargs):
        self.calls.append(kwargs)
        content = self._outputs.pop(0)
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
        )


class _FakeAsyncOpenAI:
    def __init__(self, outputs: list[str]) -> None:
        self.chat = SimpleNamespace(completions=_FakeCompletions(outputs))


class TestAiPipelineAndApi(unittest.TestCase):
    """Verify 30 knowledge files, ChromaDB RAG, LaTeX JSON parsing, and FastAPI routes."""

    def test_knowledge_count_and_rag_dedup_and_retrieval(self) -> None:
        md_files = list(DEFAULT_KNOWLEDGE_DIR.glob("*.md"))
        self.assertEqual(len(md_files), 30, "Expected 30 K12 markdown knowledge files")

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp_dir:
            rag = RagService(persist_dir=Path(tmp_dir), knowledge_dir=DEFAULT_KNOWLEDGE_DIR)
            first = rag.ingest_knowledge()
            self.assertEqual(first["status"], "ingested")
            self.assertGreater(first["added"], 30)

            second = rag.ingest_knowledge()
            self.assertEqual(second["status"], "skipped")
            self.assertEqual(second["added"], 0)
            self.assertEqual(second["total"], first["total"])

            math_hits = rag.retrieve(
                query=r"解方程 \frac{2x-1}{3} - \frac{x+2}{2} = 1 去分母漏乘",
                subject="数学",
                top_k=3,
            )
            self.assertEqual(len(math_hits), 3)
            self.assertIn("math-02", [h.doc_id for h in math_hits])

            physics_hits = rag.retrieve(
                query=r"将 220V 100W 和 220V 40W 灯泡串联接入电路哪盏灯更亮 额定功率",
                subject="物理",
                top_k=3,
            )
            self.assertEqual(len(physics_hits), 3)
            self.assertIn("physics-15", [h.doc_id for h in physics_hits])

    def test_latex_json_repair_and_validation_retry(self) -> None:
        # Simulate LLM returning markdown fences + unescaped \frac, \sqrt, \times, \neq, \right
        raw_with_unescaped_latex = r"""```json
{
  "knowledge_point": "一元一次方程与根式",
  "error_type": "计算失误",
  "diagnosis_summary": "计算 $\frac{x}{2} + \sqrt{16} \neq 0$ 时漏乘，注意 \times 2 且 \right) 对齐。",
  "guiding_hint": "先算 \sqrt{16} 再移项。",
  "variants": [
    {
      "difficulty": "基础巩固",
      "question_content": "解 $\frac{x}{3} = 2$",
      "answer": "x = 6",
      "analysis": "两边同 \times 3 得 $x = 6$。"
    }
  ],
  "cited_doc_ids": ["math-02"]
}
```"""
        parsed = parse_and_validate_json(raw_with_unescaped_latex, AgentDiagnosisOutput)
        self.assertIn(r"\frac{x}{2}", parsed.diagnosis_summary)
        self.assertIn(r"\sqrt{16}", parsed.diagnosis_summary)
        self.assertIn(r"\neq", parsed.diagnosis_summary)
        self.assertIn(r"\times 2", parsed.diagnosis_summary)
        self.assertIn(r"\right)", parsed.diagnosis_summary)

    def test_llm_client_auto_retry_once(self) -> None:
        import asyncio

        bad_json = '{"knowledge_point": "勾股定理", "error_type": "不存在的类型", "diagnosis_summary": "x", "guiding_hint": "y", "variants": [{"difficulty": "基础巩固", "question_content": "q", "answer": "a", "analysis": "b"}]}'
        good_json = '{"knowledge_point": "勾股定理", "error_type": "思路缺失", "diagnosis_summary": "未分类讨论斜边", "guiding_hint": "谁可能是斜边？", "variants": [{"difficulty": "基础巩固", "question_content": "q", "answer": "a", "analysis": "b"}]}'

        fake_client = _FakeAsyncOpenAI([bad_json, good_json])
        llm = LLMClient(client=fake_client)
        result = asyncio.run(
            llm.generate_structured(
                [{"role": "user", "content": "diagnose"}],
                AgentDiagnosisOutput,
                max_retries=1,
            )
        )
        self.assertEqual(result.error_type, "思路缺失")
        self.assertEqual(len(fake_client.chat.completions.calls), 2)

        # Exceeding max_retries=1 should raise LLMValidationError
        always_bad = _FakeAsyncOpenAI([bad_json, bad_json])
        llm_fail = LLMClient(client=always_bad)
        with self.assertRaises(LLMValidationError):
            asyncio.run(
                llm_fail.generate_structured(
                    [{"role": "user", "content": "diagnose"}],
                    AgentDiagnosisOutput,
                    max_retries=1,
                )
            )
        self.assertEqual(len(always_bad.chat.completions.calls), 2)

    def test_end_to_end_api_diagnose_history_stats_samples(self) -> None:
        step2_json = r"""{
  "knowledge_point": "一元一次方程的解法",
  "error_type": "公式误用",
  "diagnosis_summary": "去分母时右边的常数项 $1$ 漏乘了最小公倍数 $6$，且 $-\frac{x+2}{2}$ 展开未变号。",
  "guiding_hint": "分数线兼具括号作用，如果两边同乘 $6$，等号右边的 $1$ 应该变成多少？",
  "cited_doc_ids": ["math-02"]
}"""
        step3_json = r"""{
  "variants": [
    {
      "difficulty": "基础巩固",
      "question_content": "解方程：$\frac{x - 1}{2} - \frac{x + 1}{3} = 1$",
      "answer": "$x = 11$",
      "analysis": "两边同乘 $6$ 得 $3(x-1) - 2(x+1) = 6$，去括号得 $3x - 3 - 2x - 2 = 6$，解得 $x = 11$。"
    },
    {
      "difficulty": "能力提升",
      "question_content": "若关于 $x$ 的方程 $\frac{2x - a}{3} - \frac{x + 1}{2} = 1$ 的解为 $x = 5$，求 $a$ 的值。",
      "answer": "$a = -2$",
      "analysis": "先去分母得 $2(2x - a) - 3(x + 1) = 6$，代入 $x = 5$ 得 $2(10 - a) - 18 = 6$，解得 $a = -2$。"
    }
  ]
}"""
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp_dir:
            tmp_path = Path(tmp_dir)
            test_engine = create_sqlite_engine(str(tmp_path / "api_test.db"))
            init_db(target_engine=test_engine)
            TestingSession = sessionmaker(bind=test_engine, autoflush=False, autocommit=False)

            rag = RagService(persist_dir=tmp_path / "chroma", knowledge_dir=DEFAULT_KNOWLEDGE_DIR)
            rag.ingest_knowledge()
            fake_openai = _FakeAsyncOpenAI([step2_json, step3_json])
            test_workflow = AgentWorkflow(
                rag_service=rag,
                llm_client=LLMClient(client=fake_openai),
            )

            def _override_db():
                session = TestingSession()
                try:
                    yield session
                finally:
                    session.close()

            app.dependency_overrides[get_db] = _override_db
            app.dependency_overrides[_get_workflow_dep] = lambda: test_workflow
            try:
                with TestClient(app) as client:
                    samples_resp = client.get("/api/samples")
                    self.assertEqual(samples_resp.status_code, 200)
                    samples = samples_resp.json()
                    self.assertEqual(len(samples), 3)

                    diag_resp = client.post(
                        "/api/diagnose",
                        json={
                            "subject": samples[0]["subject"],
                            "grade": samples[0]["grade"],
                            "question_text": samples[0]["question_text"],
                            "student_answer": samples[0]["student_answer"],
                        },
                    )
                    self.assertEqual(diag_resp.status_code, 200, diag_resp.text)
                    diag_data = diag_resp.json()
                    self.assertEqual(diag_data["record_id"], 1)
                    self.assertEqual(diag_data["knowledge_point"], "一元一次方程的解法")
                    self.assertEqual(len(diag_data["variants"]), 2)
                    self.assertEqual(len(diag_data["rag_sources"]), 3)
                    self.assertEqual(len(diag_data["workflow_steps"]), 3)

                    history_resp = client.get("/api/history")
                    self.assertEqual(history_resp.status_code, 200)
                    history = history_resp.json()
                    self.assertEqual(len(history), 1)
                    self.assertEqual(len(history[0]["variants"]), 2)

                    stats_resp = client.get("/api/stats")
                    self.assertEqual(stats_resp.status_code, 200)
                    stats = stats_resp.json()
                    self.assertEqual(stats["total_records"], 1)
                    self.assertEqual(stats["knowledge_point_stats"][0]["knowledge_point"], "一元一次方程的解法")
                    self.assertEqual(stats["error_type_stats"][0]["error_type"], "公式误用")
            finally:
                app.dependency_overrides.clear()
                Base.metadata.drop_all(bind=test_engine)
                test_engine.dispose()


if __name__ == "__main__":
    unittest.main()
