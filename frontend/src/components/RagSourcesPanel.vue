<script setup lang="ts">
import { AlertTriangle, BookOpenCheck, ShieldCheck } from 'lucide-vue-next'
import MathMarkdown from './MathMarkdown.vue'
import type { RagSourceItem } from '../types/diagnosis'

defineProps<{
  sources: RagSourceItem[]
  hasDiagnosed: boolean
  isLoading: boolean
}>()

function formatScore(score: number): number {
  return Math.round(Math.max(0, Math.min(1, score)) * 100)
}

function scoreTone(score: number): string {
  if (score >= 0.7) return 'score--high'
  if (score >= 0.4) return 'score--mid'
  return 'score--low'
}
</script>

<template>
  <section class="panel-card rag-panel">
    <header class="panel-header">
      <div class="panel-title-wrap">
        <span class="panel-icon">
          <BookOpenCheck :size="17" />
        </span>
        <div>
          <h2>RAG 课标溯源依据</h2>
          <p>检索本地 ChromaDB K12 课标与易错点库，防止脱离课标幻觉</p>
        </div>
      </div>
      <span v-if="hasDiagnosed && sources.length > 0" class="hit-badge">
        <ShieldCheck :size="14" />
        命中 {{ sources.length }} 条
      </span>
    </header>

    <div v-if="isLoading" class="rag-placeholder">
      正在检索本地课标向量库并比对考点相关性...
    </div>

    <div v-else-if="!hasDiagnosed" class="rag-placeholder">
      提交诊断后，这里将展示命中的本地课标条文、匹配度与原文考点摘要。
    </div>

    <div v-else-if="sources.length === 0" class="rag-unmatched">
      <AlertTriangle :size="18" />
      <div>
        <strong>未命中本地课标依据</strong>
        <p>本地知识库未检索到高置信度匹配条目，系统已严格禁止编造课标条文。</p>
      </div>
    </div>

    <div v-else class="rag-list">
      <article v-for="(src, index) in sources" :key="src.doc_id" class="rag-card">
        <div class="rag-card-top">
          <div class="rag-title-group">
            <span class="rag-rank">#{{ index + 1 }}</span>
            <h3 class="rag-title">{{ src.title }}</h3>
          </div>
          <span class="rag-score" :class="scoreTone(src.score)">
            匹配度 {{ formatScore(src.score) }}%
          </span>
        </div>

        <div class="rag-meta-row">
          <code class="doc-id">{{ src.doc_id }}</code>
          <div class="score-bar">
            <div
              class="score-bar-fill"
              :class="scoreTone(src.score)"
              :style="{ width: `${formatScore(src.score)}%` }"
            />
          </div>
        </div>

        <div class="rag-content">
          <MathMarkdown :content="src.content" />
        </div>
      </article>
    </div>
  </section>
</template>

<style scoped>
.panel-card {
  background: var(--bg-surface);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-lg);
  padding: 16px 18px;
  box-shadow: var(--shadow-sm);
}

.panel-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 14px;
}

.panel-title-wrap {
  display: flex;
  align-items: flex-start;
  gap: 10px;
}

.panel-icon {
  width: 32px;
  height: 32px;
  border-radius: 9px;
  background: #ecfdf5;
  color: #059669;
  display: grid;
  place-items: center;
  flex-shrink: 0;
}

.panel-header h2 {
  margin: 0;
  font-size: 0.96rem;
  font-weight: 700;
  color: var(--text-primary);
}

.panel-header p {
  margin: 2px 0 0;
  font-size: 0.775rem;
  color: var(--text-secondary);
}

.hit-badge {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  background: #ecfdf5;
  color: #047857;
  border: 1px solid #a7f3d0;
  border-radius: 999px;
  padding: 3px 9px;
  font-size: 0.75rem;
  font-weight: 600;
  white-space: nowrap;
}

.rag-placeholder {
  border: 1px dashed #cbd5e1;
  border-radius: var(--radius-md);
  padding: 20px 14px;
  text-align: center;
  font-size: 0.835rem;
  color: #64748b;
  background: #f8fafc;
}

.rag-unmatched {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding: 12px 14px;
  border-radius: var(--radius-md);
  background: #fffbeb;
  border: 1px solid #fde68a;
  color: #92400e;
  font-size: 0.835rem;
}

.rag-unmatched p {
  margin: 4px 0 0;
  font-size: 0.78rem;
  line-height: 1.5;
}

.rag-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.rag-card {
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-md);
  padding: 12px 14px;
  background: #fafcff;
  transition: border-color 0.15s ease;
}

.rag-card:hover {
  border-color: #93c5fd;
}

.rag-card-top {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 10px;
}

.rag-title-group {
  display: flex;
  align-items: center;
  gap: 6px;
}

.rag-rank {
  font-size: 0.72rem;
  font-weight: 700;
  color: #2563eb;
  background: #dbeafe;
  padding: 1px 6px;
  border-radius: 5px;
}

.rag-title {
  margin: 0;
  font-size: 0.875rem;
  font-weight: 600;
  color: var(--text-primary);
  line-height: 1.35;
}

.rag-score {
  font-size: 0.74rem;
  font-weight: 700;
  padding: 2px 8px;
  border-radius: 999px;
  white-space: nowrap;
  font-variant-numeric: tabular-nums;
}

.score--high {
  background: #dcfce7;
  color: #15803d;
}

.score--mid {
  background: #dbeafe;
  color: #1d4ed8;
}

.score--low {
  background: #fef3c7;
  color: #b45309;
}

.rag-meta-row {
  display: flex;
  align-items: center;
  gap: 10px;
  margin: 8px 0;
}

.doc-id {
  font-size: 0.73rem;
  color: #475569;
  background: #f1f5f9;
  padding: 2px 6px;
  border-radius: 4px;
}

.score-bar {
  flex: 1;
  height: 5px;
  background: #e2e8f0;
  border-radius: 999px;
  overflow: hidden;
}

.score-bar-fill {
  height: 100%;
  border-radius: 999px;
  transition: width 0.35s ease;
}

.score-bar-fill.score--high {
  background: #16a34a;
}

.score-bar-fill.score--mid {
  background: #2563eb;
}

.score-bar-fill.score--low {
  background: #d97706;
}

.rag-content {
  margin-top: 6px;
  padding-top: 8px;
  border-top: 1px dashed #e2e8f0;
  font-size: 0.825rem;
  color: var(--text-secondary);
  max-height: 148px;
  overflow-y: auto;
}

.rag-content :deep(.math-markdown) {
  font-size: 0.825rem;
  line-height: 1.55;
}
</style>
