<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import {
  Activity,
  Eraser,
  Eye,
  EyeOff,
  GraduationCap,
  Play,
  Sparkles,
  Zap,
} from 'lucide-vue-next'
import {
  fetchHealth,
  fetchHistory,
  fetchSamples,
  fetchStats,
  submitDiagnosis,
} from '../api/diagnosis'
import AnalyticsDashboard from '../components/AnalyticsDashboard.vue'
import DiagnosisResult, { type ActiveDiagnosisView } from '../components/DiagnosisResult.vue'
import MathMarkdown from '../components/MathMarkdown.vue'
import RagSourcesPanel from '../components/RagSourcesPanel.vue'
import WorkflowStepper from '../components/WorkflowStepper.vue'
import type {
  DiagnosisHistoryItem,
  KnowledgeStatsResponse,
  SampleQuestionItem,
  WorkflowStepItem,
} from '../types/diagnosis'

const SUBJECT_OPTIONS = ['数学', '物理', '化学', '英语', '语文', '生物']
const GRADE_OPTIONS = ['初一', '初二', '初三', '高一', '高二', '高三']

const form = reactive({
  subject: '数学',
  grade: '初一',
  question_text: '',
  student_answer: '',
})

const samples = ref<SampleQuestionItem[]>([])
const activeSampleId = ref<string | null>(null)
const samplesError = ref<string | null>(null)

const showFormulaPreview = ref(true)
const isDiagnosing = ref(false)
const simulatedStepIdx = ref(0)
const workflowSteps = ref<WorkflowStepItem[]>([])
const diagnosisError = ref<string | null>(null)
const activeResult = ref<ActiveDiagnosisView | null>(null)

const stats = ref<KnowledgeStatsResponse | null>(null)
const history = ref<DiagnosisHistoryItem[]>([])
const isRefreshingDashboard = ref(false)
const backendOnline = ref<boolean | null>(null)

let stepTimer1: number | null = null
let stepTimer2: number | null = null

const hasFormulaSyntax = computed(
  () =>
    /\$[^$]+\$|\\\(.+?\\\)|\\\[.+?\\\]/.test(form.question_text) ||
    /\$[^$]+\$|\\\(.+?\\\)|\\\[.+?\\\]/.test(form.student_answer),
)

const canSubmit = computed(
  () =>
    !isDiagnosing.value &&
    form.subject.trim().length > 0 &&
    form.grade.trim().length > 0 &&
    form.question_text.trim().length > 0 &&
    form.student_answer.trim().length > 0,
)

const currentRagSources = computed(() => activeResult.value?.rag_sources ?? [])
const selectedHistoryId = computed(() =>
  activeResult.value?.mode === 'history' ? activeResult.value.record_id : null,
)

function clearStepTimers(): void {
  if (stepTimer1 !== null) {
    window.clearTimeout(stepTimer1)
    stepTimer1 = null
  }
  if (stepTimer2 !== null) {
    window.clearTimeout(stepTimer2)
    stepTimer2 = null
  }
}

async function loadSamples(): Promise<void> {
  samplesError.value = null
  try {
    samples.value = await fetchSamples()
  } catch (err) {
    samplesError.value = err instanceof Error ? err.message : '加载示例错题失败'
  }
}

async function refreshDashboard(): Promise<void> {
  isRefreshingDashboard.value = true
  try {
    const [nextStats, nextHistory] = await Promise.all([fetchStats(), fetchHistory(15)])
    stats.value = nextStats
    history.value = nextHistory
    backendOnline.value = true
  } catch {
    backendOnline.value = false
  } finally {
    isRefreshingDashboard.value = false
  }
}

async function checkBackend(): Promise<void> {
  try {
    await fetchHealth()
    backendOnline.value = true
  } catch {
    backendOnline.value = false
  }
}

function applySample(sample: SampleQuestionItem): void {
  activeSampleId.value = sample.id
  form.subject = sample.subject
  form.grade = sample.grade
  form.question_text = sample.question_text
  form.student_answer = sample.student_answer
  diagnosisError.value = null
}

function clearForm(): void {
  activeSampleId.value = null
  form.question_text = ''
  form.student_answer = ''
  diagnosisError.value = null
}

function clearHistoryView(): void {
  activeResult.value = null
  workflowSteps.value = []
}

function handleSelectHistory(item: DiagnosisHistoryItem): void {
  activeResult.value = {
    ...item,
    mode: 'history',
  }
  workflowSteps.value = [
    {
      step_name: '检索课标知识库',
      status: 'completed',
      duration_ms: 0,
      detail:
        item.rag_sources.length > 0
          ? `已从历史记录加载 ${item.rag_sources.length} 条课标依据`
          : '未命中本地课标依据',
    },
    {
      step_name: '诊断错因与引导思路',
      status: 'completed',
      duration_ms: 0,
      detail: `历史定位：${item.knowledge_point}（${item.error_type}）`,
    },
    {
      step_name: '生成分层变式题',
      status: 'completed',
      duration_ms: 0,
      detail: `已生成 ${item.variants.length} 道分层变式题`,
    },
  ]
  diagnosisError.value = null
}

async function handleDiagnose(): Promise<void> {
  if (!canSubmit.value) return

  diagnosisError.value = null
  isDiagnosing.value = true
  workflowSteps.value = []
  simulatedStepIdx.value = 0

  clearStepTimers()
  stepTimer1 = window.setTimeout(() => {
    if (isDiagnosing.value) simulatedStepIdx.value = 1
  }, 550)
  stepTimer2 = window.setTimeout(() => {
    if (isDiagnosing.value) simulatedStepIdx.value = 2
  }, 2400)

  try {
    const response = await submitDiagnosis({
      subject: form.subject,
      grade: form.grade,
      question_text: form.question_text,
      student_answer: form.student_answer,
    })
    workflowSteps.value = response.workflow_steps
    activeResult.value = {
      ...response,
      mode: 'live',
      subject: form.subject,
      grade: form.grade,
      question_text: form.question_text,
      student_answer: form.student_answer,
    }
    backendOnline.value = true
    await refreshDashboard()
  } catch (err) {
    diagnosisError.value =
      err instanceof Error ? err.message : '智能诊断请求失败，请检查后端服务与模型配置。'
  } finally {
    clearStepTimers()
    isDiagnosing.value = false
  }
}

onMounted(() => {
  void checkBackend()
  void loadSamples()
  void refreshDashboard()
})

onBeforeUnmount(() => {
  clearStepTimers()
})
</script>

<template>
  <div class="app-shell">
    <!-- Top Brand Header -->
    <header class="brand-header">
      <div class="brand-container">
        <div class="brand-left">
          <div class="brand-logo" aria-hidden="true">
            <GraduationCap :size="22" />
          </div>
          <div class="brand-text">
            <div class="brand-title-row">
              <h1>EduPulse</h1>
              <span class="brand-cn-badge">智脉学诊</span>
            </div>
            <p class="brand-subtitle">
              K12 错题智能诊断 · 课标 RAG 溯源 · 苏格拉底引导与学情看板
            </p>
          </div>
        </div>

        <div class="brand-right">
          <div
            class="status-pill"
            :class="
              backendOnline === true
                ? 'status-pill--online'
                : backendOnline === false
                  ? 'status-pill--offline'
                  : 'status-pill--checking'
            "
          >
            <Activity :size="14" />
            <span>
              {{
                backendOnline === true
                  ? '诊断引擎在线'
                  : backendOnline === false
                    ? '后端服务未连接'
                    : '检查服务中'
              }}
            </span>
          </div>
        </div>
      </div>
    </header>

    <!-- Dual-Column Main Workspace -->
    <main class="workspace-grid">
      <!-- Left Column: Diagnosis Workbench -->
      <div class="col-left">
        <!-- Quick Sample Loader -->
        <section class="card samples-card">
          <div class="samples-head">
            <div class="samples-title">
              <Zap :size="15" />
              <span>一键填入示例错题</span>
            </div>
            <span class="samples-tip">点击即填，适合现场快速演示</span>
          </div>

          <div v-if="samplesError" class="samples-error">
            <span>{{ samplesError }}</span>
            <button type="button" class="retry-btn" @click="loadSamples">重试加载</button>
          </div>

          <div v-else-if="samples.length === 0" class="samples-loading">
            正在加载典型 K12 错题示例...
          </div>

          <div v-else class="samples-grid">
            <button
              v-for="sample in samples"
              :key="sample.id"
              type="button"
              class="sample-btn"
              :class="{ 'sample-btn--active': activeSampleId === sample.id }"
              @click="applySample(sample)"
            >
              <span class="sample-title">{{ sample.title }}</span>
              <span class="sample-tag">{{ sample.tag }}</span>
            </button>
          </div>
        </section>

        <!-- Mistake Input Form -->
        <section class="card form-card">
          <div class="form-row-selectors">
            <label class="field-group">
              <span class="field-label">学科</span>
              <select v-model="form.subject" class="field-select">
                <option v-for="subj in SUBJECT_OPTIONS" :key="subj" :value="subj">
                  {{ subj }}
                </option>
              </select>
            </label>

            <label class="field-group">
              <span class="field-label">年级</span>
              <select v-model="form.grade" class="field-select">
                <option v-for="gr in GRADE_OPTIONS" :key="gr" :value="gr">
                  {{ gr }}
                </option>
              </select>
            </label>

            <button
              v-if="hasFormulaSyntax"
              type="button"
              class="preview-toggle-btn"
              @click="showFormulaPreview = !showFormulaPreview"
            >
              <component :is="showFormulaPreview ? EyeOff : Eye" :size="14" />
              <span>{{ showFormulaPreview ? '隐藏公式预览' : '显示公式预览' }}</span>
            </button>
          </div>

          <label class="field-group">
            <span class="field-label">原题题干（支持 Markdown 与 LaTeX `$...$` 公式）</span>
            <textarea
              v-model="form.question_text"
              class="field-textarea"
              rows="3"
              placeholder="例如：解方程：$\frac{2x - 1}{3} - \frac{x + 2}{2} = 1$"
              @input="activeSampleId = null"
            />
          </label>

          <div
            v-if="showFormulaPreview && hasFormulaSyntax && form.question_text.trim()"
            class="formula-preview-box"
          >
            <span class="preview-chip">题干渲染预览</span>
            <MathMarkdown :content="form.question_text" />
          </div>

          <label class="field-group">
            <span class="field-label">学生错误作答</span>
            <textarea
              v-model="form.student_answer"
              class="field-textarea"
              rows="2"
              placeholder="例如：去分母得 $2(2x - 1) - 3x + 6 = 1$，解得 $x = -3$"
              @input="activeSampleId = null"
            />
          </label>

          <div
            v-if="showFormulaPreview && hasFormulaSyntax && form.student_answer.trim()"
            class="formula-preview-box formula-preview-box--wrong"
          >
            <span class="preview-chip preview-chip--wrong">作答渲染预览</span>
            <MathMarkdown :content="form.student_answer" />
          </div>

          <div class="form-actions">
            <button
              type="button"
              class="btn-secondary"
              :disabled="isDiagnosing"
              @click="clearForm"
            >
              <Eraser :size="15" />
              <span>清空输入</span>
            </button>

            <button
              type="button"
              class="btn-primary"
              :disabled="!canSubmit"
              @click="handleDiagnose"
            >
              <Sparkles v-if="!isDiagnosing" :size="16" />
              <Play v-else :size="16" class="pulse-icon" />
              <span>{{ isDiagnosing ? '智能诊断运行中...' : '开始智能诊断' }}</span>
            </button>
          </div>
        </section>

        <!-- 3-Step Agent Workflow Bar -->
        <WorkflowStepper
          :is-running="isDiagnosing"
          :active-simulated-index="simulatedStepIdx"
          :steps="workflowSteps"
          :error-message="diagnosisError"
        />

        <!-- Diagnosis Results -->
        <DiagnosisResult
          :result="activeResult"
          :is-loading="isDiagnosing"
          @back-to-live="clearHistoryView"
        />
      </div>

      <!-- Right Column: RAG Traceability & Learning Analytics -->
      <div class="col-right">
        <RagSourcesPanel
          :sources="currentRagSources"
          :has-diagnosed="activeResult !== null"
          :is-loading="isDiagnosing"
        />

        <AnalyticsDashboard
          :stats="stats"
          :history="history"
          :selected-record-id="selectedHistoryId"
          :is-refreshing="isRefreshingDashboard"
          @select-history="handleSelectHistory"
          @refresh="refreshDashboard"
        />
      </div>
    </main>
  </div>
</template>

<style scoped>
.app-shell {
  min-height: 100vh;
  display: flex;
  flex-direction: column;
}

.brand-header {
  position: sticky;
  top: 0;
  z-index: 20;
  background: rgba(255, 255, 255, 0.92);
  backdrop-filter: blur(10px);
  border-bottom: 1px solid var(--border-subtle);
}

.brand-container {
  max-width: 1480px;
  margin: 0 auto;
  padding: 12px 24px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
}

.brand-left {
  display: flex;
  align-items: center;
  gap: 12px;
}

.brand-logo {
  width: 40px;
  height: 40px;
  border-radius: 11px;
  background: linear-gradient(135deg, #2563eb 0%, #0ea5e9 100%);
  color: #ffffff;
  display: grid;
  place-items: center;
  box-shadow: 0 4px 12px rgba(37, 99, 235, 0.24);
  flex-shrink: 0;
}

.brand-title-row {
  display: flex;
  align-items: center;
  gap: 8px;
}

.brand-text h1 {
  margin: 0;
  font-size: 1.15rem;
  font-weight: 800;
  letter-spacing: -0.01em;
  color: var(--text-primary);
}

.brand-cn-badge {
  font-size: 0.74rem;
  font-weight: 700;
  color: #1d4ed8;
  background: #dbeafe;
  padding: 2px 8px;
  border-radius: 999px;
}

.brand-subtitle {
  margin: 2px 0 0;
  font-size: 0.78rem;
  color: var(--text-secondary);
}

.status-pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 0.78rem;
  font-weight: 600;
  padding: 5px 11px;
  border-radius: 999px;
  white-space: nowrap;
}

.status-pill--online {
  background: #ecfdf5;
  color: #047857;
  border: 1px solid #a7f3d0;
}

.status-pill--offline {
  background: #fef2f2;
  color: #b91c1c;
  border: 1px solid #fecaca;
}

.status-pill--checking {
  background: #f1f5f9;
  color: #475569;
  border: 1px solid #cbd5e1;
}

.workspace-grid {
  width: 100%;
  max-width: 1480px;
  margin: 0 auto;
  padding: 20px 24px 36px;
  display: grid;
  grid-template-columns: minmax(0, 1.16fr) minmax(0, 0.94fr);
  gap: 20px;
  align-items: start;
}

.col-left,
.col-right {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.card {
  background: var(--bg-surface);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-lg);
  padding: 16px 18px;
  box-shadow: var(--shadow-sm);
}

.samples-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 10px;
}

.samples-title {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 0.875rem;
  font-weight: 700;
  color: var(--text-primary);
}

.samples-title :deep(svg) {
  color: #d97706;
}

.samples-tip {
  font-size: 0.75rem;
  color: #64748b;
}

.samples-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 9px;
}

.sample-btn {
  text-align: left;
  background: #f8fafc;
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-md);
  padding: 9px 11px;
  cursor: pointer;
  display: flex;
  flex-direction: column;
  gap: 4px;
  transition: border-color 0.15s ease, background-color 0.15s ease, transform 0.12s ease;
}

.sample-btn:hover {
  border-color: #60a5fa;
  background: #f0f7ff;
  transform: translateY(-1px);
}

.sample-btn--active {
  border-color: #2563eb;
  background: #eff6ff;
  box-shadow: 0 0 0 1px rgba(37, 99, 235, 0.2);
}

.sample-title {
  font-size: 0.8rem;
  font-weight: 600;
  color: var(--text-primary);
  line-height: 1.35;
}

.sample-tag {
  font-size: 0.72rem;
  color: #2563eb;
  font-weight: 500;
}

.samples-loading {
  font-size: 0.82rem;
  color: #64748b;
  padding: 8px 0;
}

.samples-error {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  font-size: 0.82rem;
  color: #b91c1c;
  background: #fef2f2;
  padding: 8px 12px;
  border-radius: 8px;
}

.retry-btn {
  background: #ffffff;
  border: 1px solid #fca5a5;
  color: #b91c1c;
  border-radius: 6px;
  padding: 3px 10px;
  font-size: 0.76rem;
  font-weight: 600;
  cursor: pointer;
}

.form-card {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.form-row-selectors {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  gap: 12px;
}

.field-group {
  display: flex;
  flex-direction: column;
  gap: 5px;
}

.form-row-selectors .field-group {
  min-width: 132px;
}

.field-label {
  font-size: 0.8rem;
  font-weight: 600;
  color: var(--text-secondary);
}

.field-select,
.field-textarea {
  width: 100%;
  font-family: inherit;
  font-size: 0.88rem;
  color: var(--text-primary);
  background: #ffffff;
  border: 1px solid #cbd5e1;
  border-radius: var(--radius-md);
  padding: 8px 11px;
  transition: border-color 0.15s ease, box-shadow 0.15s ease;
}

.field-select:focus,
.field-textarea:focus {
  outline: none;
  border-color: var(--accent);
  box-shadow: 0 0 0 3px rgba(37, 99, 235, 0.12);
}

.field-textarea {
  resize: vertical;
  line-height: 1.55;
}

.preview-toggle-btn {
  margin-left: auto;
  display: inline-flex;
  align-items: center;
  gap: 5px;
  background: #f8fafc;
  border: 1px solid var(--border-subtle);
  color: var(--text-secondary);
  font-size: 0.77rem;
  font-weight: 600;
  padding: 7px 10px;
  border-radius: 8px;
  cursor: pointer;
}

.preview-toggle-btn:hover {
  background: #f1f5f9;
  color: var(--text-primary);
}

.formula-preview-box {
  padding: 8px 12px;
  background: #f8fafc;
  border: 1px dashed #cbd5e1;
  border-radius: 8px;
}

.formula-preview-box--wrong {
  background: #fff8f8;
  border-color: #fecaca;
}

.preview-chip {
  display: inline-block;
  font-size: 0.7rem;
  font-weight: 600;
  color: #475569;
  margin-bottom: 3px;
}

.preview-chip--wrong {
  color: #be123c;
}

.form-actions {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 10px;
  padding-top: 4px;
}

.btn-secondary,
.btn-primary {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 7px;
  font-family: inherit;
  font-size: 0.875rem;
  font-weight: 600;
  border-radius: var(--radius-md);
  padding: 9px 16px;
  cursor: pointer;
  transition: background-color 0.15s ease, transform 0.1s ease, box-shadow 0.15s ease;
}

.btn-secondary {
  background: #f8fafc;
  border: 1px solid #cbd5e1;
  color: #475569;
}

.btn-secondary:hover:not(:disabled) {
  background: #f1f5f9;
  color: var(--text-primary);
}

.btn-primary {
  background: linear-gradient(135deg, #2563eb 0%, #1d4ed8 100%);
  border: 1px solid #1d4ed8;
  color: #ffffff;
  box-shadow: 0 4px 12px rgba(37, 99, 235, 0.24);
}

.btn-primary:hover:not(:disabled) {
  background: linear-gradient(135deg, #1d4ed8 0%, #1e40af 100%);
  transform: translateY(-1px);
}

.btn-secondary:disabled,
.btn-primary:disabled {
  opacity: 0.55;
  cursor: not-allowed;
  transform: none;
  box-shadow: none;
}

.pulse-icon {
  animation: pulse 1s ease-in-out infinite;
}

@keyframes pulse {
  0%,
  100% {
    opacity: 1;
  }
  50% {
    opacity: 0.45;
  }
}

@media (max-width: 1080px) {
  .workspace-grid {
    grid-template-columns: 1fr;
    padding: 16px;
  }
}

@media (max-width: 720px) {
  .brand-container {
    padding: 12px 16px;
    flex-wrap: wrap;
  }

  .samples-grid {
    grid-template-columns: 1fr;
  }
}
</style>
