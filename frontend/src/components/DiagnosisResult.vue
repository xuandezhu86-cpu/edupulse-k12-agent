<script setup lang="ts">
import { ref, watch } from 'vue'
import {
  ChevronDown,
  ChevronUp,
  Compass,
  History,
  Lightbulb,
  Sparkles,
  Stethoscope,
} from 'lucide-vue-next'
import MathMarkdown from './MathMarkdown.vue'
import type { DiagnosisHistoryItem, DiagnosisResponse, ErrorType } from '../types/diagnosis'

export type ActiveDiagnosisView =
  | (DiagnosisResponse & {
      mode: 'live'
      subject?: string
      grade?: string
      question_text?: string
      student_answer?: string
    })
  | (DiagnosisHistoryItem & { mode: 'history' })

const props = defineProps<{
  result: ActiveDiagnosisView | null
  isLoading: boolean
}>()

const emit = defineEmits<{
  (e: 'backToLive'): void
}>()

const expandedVariants = ref<Record<number, boolean>>({})

watch(
  () => props.result?.record_id,
  () => {
    expandedVariants.value = {}
  },
)

function toggleVariant(index: number): void {
  expandedVariants.value[index] = !expandedVariants.value[index]
}

const ERROR_TYPE_CLASS: Record<ErrorType, string> = {
  概念混淆: 'badge--purple',
  计算失误: 'badge--amber',
  审题偏差: 'badge--sky',
  公式误用: 'badge--rose',
  思路缺失: 'badge--indigo',
}

function formatTime(iso: string): string {
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return iso
  return date.toLocaleString('zh-CN', {
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  })
}
</script>

<template>
  <section class="result-wrapper">
    <!-- Loading skeleton -->
    <div v-if="isLoading" class="result-card result-skeleton">
      <div class="skeleton-line skeleton-line--title" />
      <div class="skeleton-box" />
      <div class="skeleton-box" />
      <div class="skeleton-box skeleton-box--tall" />
    </div>

    <!-- Empty state -->
    <div v-else-if="!result" class="result-card result-empty">
      <div class="empty-icon">
        <Stethoscope :size="28" />
      </div>
      <h3>等待错题诊断</h3>
      <p>
        请在上方选择“一键填入示例错题”，或手动输入题干与学生错误作答后点击<strong>开始智能诊断</strong>。
      </p>
    </div>

    <!-- Diagnosis output -->
    <div v-else class="result-stack">
      <!-- History mode banner -->
      <div v-if="result.mode === 'history'" class="history-banner">
        <div class="history-banner-left">
          <History :size="16" />
          <span>
            正在回看历史记录 #{{ result.record_id }}（{{ result.subject }} · {{ result.grade }}）
          </span>
        </div>
        <button type="button" class="btn-link" @click="emit('backToLive')">
          清空回看
        </button>
      </div>

      <!-- Summary meta card -->
      <div class="result-card result-meta-card">
        <div class="meta-top">
          <div class="meta-tags">
            <span class="kp-badge">
              <Compass :size="14" />
              核心考点：{{ result.knowledge_point }}
            </span>
            <span class="error-badge" :class="ERROR_TYPE_CLASS[result.error_type] ?? 'badge--rose'">
              {{ result.error_type }}
            </span>
          </div>
          <span class="meta-time">
            记录 #{{ result.record_id }} · {{ formatTime(result.created_at) }}
          </span>
        </div>

        <div v-if="result.mode === 'history'" class="history-snapshot">
          <div class="snapshot-item">
            <span class="snapshot-label">原题回顾：</span>
            <MathMarkdown :content="result.question_text" />
          </div>
          <div class="snapshot-item snapshot-item--wrong">
            <span class="snapshot-label">学生作答：</span>
            <MathMarkdown :content="result.student_answer" />
          </div>
        </div>
      </div>

      <!-- 1. Error Diagnosis -->
      <article class="result-card section-diagnosis">
        <header class="section-header">
          <span class="section-icon section-icon--diagnosis">
            <Stethoscope :size="16" />
          </span>
          <h3>错因诊断</h3>
        </header>
        <div class="section-body">
          <MathMarkdown :content="result.diagnosis_summary" />
        </div>
      </article>

      <!-- 2. Socratic Guiding Hint -->
      <article class="result-card section-socratic">
        <header class="section-header">
          <span class="section-icon section-icon--socratic">
            <Lightbulb :size="16" />
          </span>
          <h3>苏格拉底引导提问</h3>
          <span class="section-subtitle">启发式追问 · 引导自主纠偏</span>
        </header>
        <div class="section-body socratic-quote">
          <MathMarkdown :content="result.guiding_hint" />
        </div>
      </article>

      <!-- 3. Variant Questions -->
      <article class="result-card section-variants">
        <header class="section-header">
          <span class="section-icon section-icon--variants">
            <Sparkles :size="16" />
          </span>
          <h3>分层变式训练题</h3>
          <span class="section-subtitle">共 {{ result.variants.length }} 题 · 举一反三巩固</span>
        </header>

        <div class="variant-list">
          <div
            v-for="(variant, idx) in result.variants"
            :key="idx"
            class="variant-item"
          >
            <div class="variant-head">
              <span class="variant-index">变式 {{ idx + 1 }}</span>
              <span
                class="difficulty-pill"
                :class="
                  variant.difficulty === '基础巩固'
                    ? 'difficulty-pill--base'
                    : 'difficulty-pill--adv'
                "
              >
                {{ variant.difficulty }}
              </span>
            </div>

            <div class="variant-question">
              <MathMarkdown :content="variant.question_content" />
            </div>

            <div class="variant-actions">
              <button
                type="button"
                class="toggle-answer-btn"
                @click="toggleVariant(idx)"
              >
                <component :is="expandedVariants[idx] ? ChevronUp : ChevronDown" :size="15" />
                <span>{{ expandedVariants[idx] ? '收起答案与解析' : '查看答案与解析' }}</span>
              </button>
            </div>

            <div v-if="expandedVariants[idx]" class="variant-solution">
              <div class="solution-block">
                <span class="solution-label">参考答案</span>
                <MathMarkdown :content="variant.answer" />
              </div>
              <div class="solution-block">
                <span class="solution-label">详细解析</span>
                <MathMarkdown :content="variant.analysis" />
              </div>
            </div>
          </div>
        </div>
      </article>
    </div>
  </section>
</template>

<style scoped>
.result-wrapper {
  display: flex;
  flex-direction: column;
}

.result-stack {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.result-card {
  background: var(--bg-surface);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-lg);
  padding: 16px 18px;
  box-shadow: var(--shadow-sm);
}

.result-empty {
  text-align: center;
  padding: 42px 24px;
  color: var(--text-secondary);
}

.empty-icon {
  width: 52px;
  height: 52px;
  margin: 0 auto 12px;
  border-radius: 14px;
  background: #eff6ff;
  color: var(--accent);
  display: grid;
  place-items: center;
}

.result-empty h3 {
  margin: 0 0 6px;
  font-size: 1rem;
  color: var(--text-primary);
}

.result-empty p {
  margin: 0 auto;
  max-width: 440px;
  font-size: 0.875rem;
  line-height: 1.6;
}

.history-banner {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 10px 14px;
  border-radius: var(--radius-md);
  background: #eff6ff;
  border: 1px solid #bfdbfe;
  color: #1e40af;
  font-size: 0.835rem;
  font-weight: 500;
}

.history-banner-left {
  display: flex;
  align-items: center;
  gap: 8px;
}

.btn-link {
  background: none;
  border: none;
  color: #1d4ed8;
  font-size: 0.8125rem;
  font-weight: 600;
  cursor: pointer;
  padding: 2px 6px;
  border-radius: 6px;
}

.btn-link:hover {
  background: #dbeafe;
}

.result-meta-card {
  padding: 14px 18px;
}

.meta-top {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}

.meta-tags {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.kp-badge {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  background: #eff6ff;
  color: #1d4ed8;
  border: 1px solid #bfdbfe;
  border-radius: 8px;
  padding: 4px 10px;
  font-size: 0.835rem;
  font-weight: 600;
}

.error-badge {
  font-size: 0.8rem;
  font-weight: 600;
  padding: 4px 10px;
  border-radius: 999px;
}

.badge--purple {
  background: #f3e8ff;
  color: #7e22ce;
}

.badge--amber {
  background: #fef3c7;
  color: #b45309;
}

.badge--sky {
  background: #e0f2fe;
  color: #0369a1;
}

.badge--rose {
  background: #ffe4e6;
  color: #be123c;
}

.badge--indigo {
  background: #e0e7ff;
  color: #4338ca;
}

.meta-time {
  font-size: 0.78rem;
  color: #64748b;
  font-variant-numeric: tabular-nums;
}

.history-snapshot {
  margin-top: 12px;
  padding-top: 12px;
  border-top: 1px dashed var(--border-subtle);
  display: grid;
  gap: 8px;
}

.snapshot-item {
  background: #f8fafc;
  border-radius: 8px;
  padding: 8px 12px;
  font-size: 0.85rem;
}

.snapshot-item--wrong {
  background: #fff1f2;
}

.snapshot-label {
  display: block;
  font-size: 0.76rem;
  font-weight: 600;
  color: #64748b;
  margin-bottom: 3px;
}

.section-header {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 12px;
}

.section-header h3 {
  margin: 0;
  font-size: 0.96rem;
  font-weight: 700;
  color: var(--text-primary);
}

.section-subtitle {
  margin-left: auto;
  font-size: 0.76rem;
  color: #64748b;
}

.section-icon {
  width: 28px;
  height: 28px;
  border-radius: 8px;
  display: grid;
  place-items: center;
  flex-shrink: 0;
}

.section-icon--diagnosis {
  background: #fee2e2;
  color: #dc2626;
}

.section-icon--socratic {
  background: #fef3c7;
  color: #d97706;
}

.section-icon--variants {
  background: #e0f2fe;
  color: #0284c7;
}

.section-diagnosis {
  border-left: 4px solid #ef4444;
}

.section-socratic {
  border-left: 4px solid #f59e0b;
  background: linear-gradient(180deg, #fffdf7 0%, #ffffff 100%);
}

.socratic-quote {
  background: #fffbeb;
  border: 1px solid #fde68a;
  border-radius: var(--radius-md);
  padding: 12px 14px;
}

.section-variants {
  border-left: 4px solid #0ea5e9;
}

.variant-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.variant-item {
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-md);
  padding: 14px;
  background: #fcfdff;
}

.variant-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 10px;
}

.variant-index {
  font-size: 0.85rem;
  font-weight: 700;
  color: var(--text-primary);
}

.difficulty-pill {
  font-size: 0.74rem;
  font-weight: 600;
  padding: 2px 9px;
  border-radius: 999px;
}

.difficulty-pill--base {
  background: #dcfce7;
  color: #15803d;
}

.difficulty-pill--adv {
  background: #e0e7ff;
  color: #4338ca;
}

.variant-question {
  color: var(--text-primary);
}

.variant-actions {
  margin-top: 10px;
}

.toggle-answer-btn {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  background: #f1f5f9;
  border: 1px solid #cbd5e1;
  color: #334155;
  font-size: 0.8rem;
  font-weight: 600;
  padding: 5px 11px;
  border-radius: 7px;
  cursor: pointer;
  transition: background-color 0.15s ease, border-color 0.15s ease;
}

.toggle-answer-btn:hover {
  background: #e2e8f0;
  border-color: #94a3b8;
}

.variant-solution {
  margin-top: 12px;
  padding: 12px 14px;
  border-radius: 8px;
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.solution-block {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.solution-label {
  font-size: 0.75rem;
  font-weight: 700;
  color: #0f766e;
  text-transform: uppercase;
  letter-spacing: 0.02em;
}

.result-skeleton {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.skeleton-line,
.skeleton-box {
  background: linear-gradient(90deg, #f1f5f9 25%, #e2e8f0 50%, #f1f5f9 75%);
  background-size: 200% 100%;
  animation: shimmer 1.4s infinite;
  border-radius: 8px;
}

.skeleton-line--title {
  height: 24px;
  width: 55%;
}

.skeleton-box {
  height: 82px;
}

.skeleton-box--tall {
  height: 140px;
}

@keyframes shimmer {
  0% {
    background-position: 200% 0;
  }
  100% {
    background-position: -200% 0;
  }
}
</style>
