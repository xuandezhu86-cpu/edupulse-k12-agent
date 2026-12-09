/** TypeScript contracts aligned with backend/app/schemas/diagnosis.py */

export type ErrorType =
  | '概念混淆'
  | '计算失误'
  | '审题偏差'
  | '公式误用'
  | '思路缺失'

export type DifficultyLevel = '基础巩固' | '能力提升'

export type StepStatus = 'pending' | 'running' | 'completed' | 'failed' | 'skipped'

export interface DiagnosisRequest {
  subject: string
  grade: string
  question_text: string
  student_answer: string
}

export interface RagSourceItem {
  doc_id: string
  title: string
  content: string
  score: number
}

export interface VariantQuestionItem {
  difficulty: DifficultyLevel
  question_content: string
  answer: string
  analysis: string
}

export interface WorkflowStepItem {
  step_name: string
  status: StepStatus
  duration_ms: number
  detail: string
}

export interface DiagnosisResponse {
  record_id: number
  knowledge_point: string
  error_type: ErrorType
  diagnosis_summary: string
  guiding_hint: string
  variants: VariantQuestionItem[]
  rag_sources: RagSourceItem[]
  workflow_steps: WorkflowStepItem[]
  created_at: string
}

export interface KnowledgePointStatItem {
  knowledge_point: string
  count: number
}

export interface ErrorTypeStatItem {
  error_type: string
  count: number
}

export interface KnowledgeStatsResponse {
  total_records: number
  knowledge_point_stats: KnowledgePointStatItem[]
  error_type_stats: ErrorTypeStatItem[]
}

export interface DiagnosisHistoryItem {
  record_id: number
  subject: string
  grade: string
  question_text: string
  student_answer: string
  knowledge_point: string
  error_type: ErrorType
  diagnosis_summary: string
  guiding_hint: string
  rag_sources: RagSourceItem[]
  variants: VariantQuestionItem[]
  created_at: string
}

export interface SampleQuestionItem {
  id: string
  title: string
  subject: string
  grade: string
  question_text: string
  student_answer: string
  tag: string
}
