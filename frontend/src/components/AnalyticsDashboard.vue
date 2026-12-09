<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as echarts from 'echarts'
import { BarChart3, Clock, PieChart, RefreshCw } from 'lucide-vue-next'
import type { DiagnosisHistoryItem, KnowledgeStatsResponse } from '../types/diagnosis'

const props = defineProps<{
  stats: KnowledgeStatsResponse | null
  history: DiagnosisHistoryItem[]
  selectedRecordId: number | null
  isRefreshing: boolean
}>()

const emit = defineEmits<{
  (e: 'selectHistory', item: DiagnosisHistoryItem): void
  (e: 'refresh'): void
}>()

const barChartEl = ref<HTMLDivElement | null>(null)
const pieChartEl = ref<HTMLDivElement | null>(null)

let barChart: echarts.ECharts | null = null
let pieChart: echarts.ECharts | null = null
let resizeObserver: ResizeObserver | null = null

const hasStatsData = computed(() => (props.stats?.total_records ?? 0) > 0)

const ERROR_TYPE_COLORS: Record<string, string> = {
  概念混淆: '#8b5cf6',
  公式误用: '#f43f5e',
  计算失误: '#f59e0b',
  审题偏差: '#0ea5e9',
  思路缺失: '#6366f1',
}

function renderBarChart(): void {
  if (!barChartEl.value) return
  if (!barChart) {
    barChart = echarts.init(barChartEl.value)
  }

  const rawItems = (props.stats?.knowledge_point_stats ?? []).slice(0, 7)
  // Reverse so highest count sits at the top of horizontal bar chart
  const ordered = [...rawItems].reverse()

  barChart.setOption({
    tooltip: {
      trigger: 'axis',
      axisPointer: { type: 'shadow' },
    },
    grid: {
      top: 10,
      right: 26,
      bottom: 18,
      left: 10,
      containLabel: true,
    },
    xAxis: {
      type: 'value',
      minInterval: 1,
      splitLine: {
        lineStyle: { color: '#f1f5f9' },
      },
      axisLabel: {
        color: '#64748b',
        fontSize: 11,
      },
    },
    yAxis: {
      type: 'category',
      data: ordered.map((item) => item.knowledge_point),
      axisLine: { lineStyle: { color: '#e2e8f0' } },
      axisTick: { show: false },
      axisLabel: {
        color: '#334155',
        fontSize: 11,
        width: 115,
        overflow: 'truncate',
      },
    },
    series: [
      {
        name: '错题频次',
        type: 'bar',
        barMaxWidth: 18,
        data: ordered.map((item) => item.count),
        itemStyle: {
          borderRadius: [0, 6, 6, 0],
          color: new echarts.graphic.LinearGradient(0, 0, 1, 0, [
            { offset: 0, color: '#3b82f6' },
            { offset: 1, color: '#0ea5e9' },
          ]),
        },
        label: {
          show: true,
          position: 'right',
          color: '#334155',
          fontSize: 11,
        },
      },
    ],
  })
}

function renderPieChart(): void {
  if (!pieChartEl.value) return
  if (!pieChart) {
    pieChart = echarts.init(pieChartEl.value)
  }

  const items = props.stats?.error_type_stats ?? []

  pieChart.setOption({
    tooltip: {
      trigger: 'item',
      formatter: '{b}: {c} 次 ({d}%)',
    },
    legend: {
      bottom: 0,
      icon: 'circle',
      itemWidth: 8,
      itemHeight: 8,
      textStyle: {
        color: '#475569',
        fontSize: 11,
      },
    },
    series: [
      {
        name: '错误类型',
        type: 'pie',
        radius: ['42%', '68%'],
        center: ['50%', '43%'],
        avoidLabelOverlap: true,
        itemStyle: {
          borderRadius: 5,
          borderColor: '#ffffff',
          borderWidth: 2,
        },
        label: {
          show: false,
        },
        data: items.map((item) => ({
          name: item.error_type,
          value: item.count,
          itemStyle: {
            color: ERROR_TYPE_COLORS[item.error_type] ?? '#64748b',
          },
        })),
      },
    ],
  })
}

async function syncCharts(): Promise<void> {
  if (!hasStatsData.value) {
    barChart?.dispose()
    pieChart?.dispose()
    barChart = null
    pieChart = null
    return
  }
  await nextTick()
  renderBarChart()
  renderPieChart()
}

watch(
  () => props.stats,
  () => {
    void syncCharts()
  },
  { deep: true },
)

onMounted(() => {
  void syncCharts()
  resizeObserver = new ResizeObserver(() => {
    barChart?.resize()
    pieChart?.resize()
  })
  if (barChartEl.value) resizeObserver.observe(barChartEl.value)
  if (pieChartEl.value) resizeObserver.observe(pieChartEl.value)
})

onBeforeUnmount(() => {
  resizeObserver?.disconnect()
  barChart?.dispose()
  pieChart?.dispose()
})

function plainPreview(text: string): string {
  return text.replace(/\$+/g, '').replace(/\s+/g, ' ').trim()
}

function formatDateTime(iso: string): string {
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
  <section class="panel-card analytics-panel">
    <header class="panel-header">
      <div class="panel-title-wrap">
        <span class="panel-icon">
          <BarChart3 :size="17" />
        </span>
        <div>
          <h2>学情看板与历史回溯</h2>
          <p>实时聚合薄弱考点排行与错因分布，每次诊断后自动刷新</p>
        </div>
      </div>

      <button
        type="button"
        class="refresh-btn"
        :disabled="isRefreshing"
        title="刷新学情统计与历史"
        @click="emit('refresh')"
      >
        <RefreshCw :size="14" :class="{ spin: isRefreshing }" />
        <span>刷新</span>
      </button>
    </header>

    <!-- KPI strip -->
    <div class="kpi-row">
      <div class="kpi-box">
        <span class="kpi-label">累计诊断错题</span>
        <strong class="kpi-value">{{ stats?.total_records ?? 0 }}</strong>
      </div>
      <div class="kpi-box">
        <span class="kpi-label">薄弱考点数</span>
        <strong class="kpi-value">{{ stats?.knowledge_point_stats.length ?? 0 }}</strong>
      </div>
      <div class="kpi-box">
        <span class="kpi-label">高频错因</span>
        <strong class="kpi-value kpi-value--sm">
          {{ stats?.error_type_stats[0]?.error_type ?? '暂无' }}
        </strong>
      </div>
    </div>

    <!-- Charts -->
    <div v-if="!hasStatsData" class="charts-empty">
      暂无学情统计数据，完成首次诊断后自动生成薄弱考点排行与错误类型分布图。
    </div>

    <div v-else class="charts-grid">
      <div class="chart-card">
        <div class="chart-title">
          <BarChart3 :size="14" />
          <span>薄弱知识点排行</span>
        </div>
        <div ref="barChartEl" class="chart-canvas" />
      </div>

      <div class="chart-card">
        <div class="chart-title">
          <PieChart :size="14" />
          <span>错误类型分布</span>
        </div>
        <div ref="pieChartEl" class="chart-canvas" />
      </div>
    </div>

    <!-- Recent history list -->
    <div class="history-section">
      <div class="history-header">
        <span class="history-title">
          <Clock :size="14" />
          最近错题历史（点击回看详情）
        </span>
        <span class="history-count">共 {{ history.length }} 条</span>
      </div>

      <div v-if="history.length === 0" class="history-empty">
        暂无历史诊断记录
      </div>

      <ul v-else class="history-list">
        <li v-for="item in history" :key="item.record_id">
          <button
            type="button"
            class="history-item"
            :class="{ 'history-item--active': selectedRecordId === item.record_id }"
            @click="emit('selectHistory', item)"
          >
            <div class="history-item-top">
              <span class="subject-tag">{{ item.subject }} · {{ item.grade }}</span>
              <span class="kp-name">{{ item.knowledge_point }}</span>
              <span class="type-pill">{{ item.error_type }}</span>
            </div>
            <p class="history-preview">{{ plainPreview(item.question_text) }}</p>
            <span class="history-time">#{{ item.record_id }} · {{ formatDateTime(item.created_at) }}</span>
          </button>
        </li>
      </ul>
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
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.panel-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 10px;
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
  background: #eff6ff;
  color: #2563eb;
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

.refresh-btn {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  background: #f8fafc;
  border: 1px solid var(--border-subtle);
  color: var(--text-secondary);
  font-size: 0.78rem;
  font-weight: 600;
  padding: 5px 10px;
  border-radius: 8px;
  cursor: pointer;
  transition: background-color 0.15s ease, color 0.15s ease;
}

.refresh-btn:hover:not(:disabled) {
  background: #f1f5f9;
  color: var(--text-primary);
}

.refresh-btn:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.kpi-row {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
}

.kpi-box {
  background: #f8fafc;
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-md);
  padding: 10px 12px;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.kpi-label {
  font-size: 0.74rem;
  color: #64748b;
}

.kpi-value {
  font-size: 1.2rem;
  font-weight: 700;
  color: var(--text-primary);
  font-variant-numeric: tabular-nums;
}

.kpi-value--sm {
  font-size: 0.98rem;
  line-height: 1.5;
}

.charts-empty {
  border: 1px dashed #cbd5e1;
  border-radius: var(--radius-md);
  padding: 24px 14px;
  text-align: center;
  font-size: 0.835rem;
  color: #64748b;
  background: #f8fafc;
}

.charts-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
}

.chart-card {
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-md);
  padding: 10px 10px 6px;
  background: #ffffff;
}

.chart-title {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 0.8rem;
  font-weight: 600;
  color: var(--text-primary);
  margin-bottom: 4px;
}

.chart-canvas {
  width: 100%;
  height: 215px;
}

.history-section {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.history-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.history-title {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 0.84rem;
  font-weight: 600;
  color: var(--text-primary);
}

.history-count {
  font-size: 0.75rem;
  color: #64748b;
}

.history-empty {
  padding: 16px;
  text-align: center;
  font-size: 0.82rem;
  color: #64748b;
  background: #f8fafc;
  border-radius: var(--radius-md);
}

.history-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
  max-height: 290px;
  overflow-y: auto;
}

.history-item {
  width: 100%;
  text-align: left;
  background: #f8fafc;
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-md);
  padding: 10px 12px;
  cursor: pointer;
  display: flex;
  flex-direction: column;
  gap: 4px;
  transition: border-color 0.15s ease, background-color 0.15s ease;
}

.history-item:hover {
  border-color: #93c5fd;
  background: #f0f7ff;
}

.history-item--active {
  border-color: #2563eb;
  background: #eff6ff;
  box-shadow: 0 0 0 1px rgba(37, 99, 235, 0.25);
}

.history-item-top {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}

.subject-tag {
  font-size: 0.72rem;
  font-weight: 600;
  color: #0369a1;
  background: #e0f2fe;
  padding: 1px 7px;
  border-radius: 5px;
}

.kp-name {
  font-size: 0.82rem;
  font-weight: 600;
  color: var(--text-primary);
}

.type-pill {
  margin-left: auto;
  font-size: 0.72rem;
  font-weight: 600;
  color: #475569;
  background: #e2e8f0;
  padding: 1px 7px;
  border-radius: 999px;
}

.history-preview {
  margin: 0;
  font-size: 0.79rem;
  color: var(--text-secondary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.history-time {
  font-size: 0.72rem;
  color: #94a3b8;
  font-variant-numeric: tabular-nums;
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

@media (max-width: 1200px) {
  .charts-grid {
    grid-template-columns: 1fr;
  }
}
</style>
