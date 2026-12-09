<script setup lang="ts">
import { computed } from 'vue'
import { CheckCircle2, Circle, Loader2, XCircle } from 'lucide-vue-next'
import type { StepStatus, WorkflowStepItem } from '../types/diagnosis'

const props = defineProps<{
  isRunning: boolean
  activeSimulatedIndex: number
  steps: WorkflowStepItem[]
  errorMessage: string | null
}>()

interface DisplayStep {
  index: number
  label: string
  status: StepStatus
  durationMs: number | null
  detail: string
}

const DEFAULT_LABELS = [
  '1. 检索课标知识库',
  '2. 诊断错因与引导思路',
  '3. 生成分层变式题',
]

const displaySteps = computed<DisplayStep[]>(() => {
  if (props.steps.length > 0 && !props.isRunning) {
    return DEFAULT_LABELS.map((fallbackLabel, idx) => {
      const backendStep = props.steps[idx]
      if (!backendStep) {
        return {
          index: idx,
          label: fallbackLabel,
          status: props.errorMessage ? 'skipped' : 'pending',
          durationMs: null,
          detail: '',
        }
      }
      return {
        index: idx,
        label: `${idx + 1}. ${backendStep.step_name}`,
        status: backendStep.status,
        durationMs: backendStep.duration_ms,
        detail: backendStep.detail,
      }
    })
  }

  return DEFAULT_LABELS.map((label, idx) => {
    let status: StepStatus = 'pending'
    let detail = '等待执行'

    if (props.isRunning) {
      if (idx < props.activeSimulatedIndex) {
        status = 'completed'
        detail = '已完成'
      } else if (idx === props.activeSimulatedIndex) {
        status = 'running'
        detail =
          idx === 0
            ? '正在检索 ChromaDB 本地课标与易错点...'
            : idx === 1
              ? '正在定位错因并生成苏格拉底引导...'
              : '正在命制基础巩固与能力提升变式题...'
      }
    } else if (props.errorMessage) {
      status = idx === 0 ? 'failed' : 'skipped'
      detail = idx === 0 ? '执行中断' : '已跳过'
    }

    return {
      index: idx,
      label,
      status,
      durationMs: null,
      detail,
    }
  })
})
</script>

<template>
  <section class="stepper-card" aria-label="Agent 执行状态">
    <div class="stepper-header">
      <span class="stepper-title">多步 Agent 诊断工作流</span>
      <span v-if="isRunning" class="stepper-badge stepper-badge--running">执行中</span>
      <span v-else-if="errorMessage" class="stepper-badge stepper-badge--failed">执行失败</span>
      <span v-else-if="steps.length > 0" class="stepper-badge stepper-badge--done">已完成</span>
      <span v-else class="stepper-badge stepper-badge--idle">待触发</span>
    </div>

    <div class="stepper-track">
      <div
        v-for="step in displaySteps"
        :key="step.index"
        class="step-item"
        :class="`step-item--${step.status}`"
      >
        <div class="step-head">
          <span class="step-icon">
            <Loader2 v-if="step.status === 'running'" :size="16" class="spin" />
            <CheckCircle2 v-else-if="step.status === 'completed'" :size="16" />
            <XCircle v-else-if="step.status === 'failed'" :size="16" />
            <Circle v-else :size="16" />
          </span>
          <span class="step-label">{{ step.label }}</span>
          <span v-if="step.durationMs !== null" class="step-duration">
            {{ step.durationMs }} ms
          </span>
        </div>
        <p v-if="step.detail" class="step-detail">{{ step.detail }}</p>
      </div>
    </div>

    <div v-if="errorMessage" class="stepper-error">
      <strong>诊断中断：</strong>{{ errorMessage }}
    </div>
  </section>
</template>

<style scoped>
.stepper-card {
  background: var(--bg-surface);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-lg);
  padding: 14px 16px;
  box-shadow: var(--shadow-sm);
}

.stepper-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 12px;
}

.stepper-title {
  font-size: 0.875rem;
  font-weight: 600;
  color: var(--text-primary);
}

.stepper-badge {
  font-size: 0.75rem;
  font-weight: 600;
  padding: 2px 8px;
  border-radius: 999px;
}

.stepper-badge--idle {
  background: #f1f5f9;
  color: #64748b;
}

.stepper-badge--running {
  background: #dbeafe;
  color: #1d4ed8;
}

.stepper-badge--done {
  background: #dcfce7;
  color: #15803d;
}

.stepper-badge--failed {
  background: #fee2e2;
  color: #b91c1c;
}

.stepper-track {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
}

.step-item {
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-md);
  padding: 10px 12px;
  background: #f8fafc;
  transition: border-color 0.2s ease, background-color 0.2s ease;
}

.step-item--running {
  border-color: #60a5fa;
  background: #eff6ff;
}

.step-item--completed {
  border-color: #86efac;
  background: #f0fdf4;
}

.step-item--failed {
  border-color: #fca5a5;
  background: #fef2f2;
}

.step-head {
  display: flex;
  align-items: center;
  gap: 6px;
}

.step-icon {
  display: inline-flex;
  align-items: center;
  flex-shrink: 0;
  color: #94a3b8;
}

.step-item--running .step-icon {
  color: #2563eb;
}

.step-item--completed .step-icon {
  color: #16a34a;
}

.step-item--failed .step-icon {
  color: #dc2626;
}

.step-label {
  font-size: 0.8125rem;
  font-weight: 600;
  color: var(--text-primary);
  line-height: 1.3;
}

.step-duration {
  margin-left: auto;
  font-size: 0.72rem;
  color: #64748b;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}

.step-detail {
  margin: 6px 0 0;
  font-size: 0.76rem;
  color: var(--text-secondary);
  line-height: 1.45;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.stepper-error {
  margin-top: 10px;
  padding: 9px 12px;
  border-radius: var(--radius-md);
  background: #fef2f2;
  border: 1px solid #fecaca;
  color: #991b1b;
  font-size: 0.8125rem;
  line-height: 1.5;
}

.spin {
  animation: spin 1s linear infinite;
}

@keyframes spin {
  from {
    transform: rotate(0deg);
  }
  to {
    transform: rotate(360deg);
  }
}

@media (max-width: 768px) {
  .stepper-track {
    grid-template-columns: 1fr;
  }
}
</style>
