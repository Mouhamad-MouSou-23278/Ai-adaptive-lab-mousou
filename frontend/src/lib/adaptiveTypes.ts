export interface CoursePolicies {
  allow_full_solutions: boolean;
  attempt_before_hint: number;
  max_hints_per_lesson: number;
  required_objective_codes: string[];
  locked_kc_keys: string[];
}

export interface CourseObjective {
  id: string;
  code: string;
  title: string;
  description: string;
  order_index: number;
  is_required: boolean;
}

export interface KnowledgeComponent {
  id: string;
  kc_key: string;
  name: string;
  description: string;
  objective_id: string | null;
  difficulty: number;
  prerequisites: string[];
  bkt_p_l0: number;
  bkt_p_t: number;
  bkt_p_g: number;
  bkt_p_s: number;
  is_locked: boolean;
  order_index: number;
}

export interface CourseBlueprint {
  id: string;
  instructor_id: string;
  code: string;
  title: string;
  description: string;
  language: string;
  status: string;
  policies: CoursePolicies;
  objectives: CourseObjective[];
  knowledge_components: KnowledgeComponent[];
  topological_order: string[];
  linked_labs: Array<{
    lab_id: string;
    course_code: string;
    course_name: string;
    template_id: string;
    kc_id: string;
    kc_key: string;
  }>;
}

export interface BlueprintCreatePayload {
  code: string;
  title: string;
  description: string;
  language: "java" | "python" | "cpp" | "javascript" | "sql";
  policies: CoursePolicies;
  objectives: Array<{
    code: string;
    title: string;
    description: string;
    order_index: number;
    is_required: boolean;
  }>;
  knowledge_components: Array<{
    kc_key: string;
    name: string;
    description: string;
    objective_code?: string | null;
    difficulty: number;
    prerequisites: string[];
    order_index: number;
    is_locked?: boolean;
  }>;
}

export interface LessonContentTemplate {
  overview: string;
  key_concepts: Array<{ heading: string; explanation: string }>;
  code_example_title: string;
  code_example: string;
  sql_example?: string | null;
  common_pitfalls: string[];
  practice_prompt: string;
  alternative_explanation: string;
}

export interface LessonVersionOut {
  id: string;
  lesson_id: string;
  version_number: number;
  template_type: string;
  content: LessonContentTemplate;
  validation_status: string;
  validation_errors: string[];
  is_approved: boolean;
  approved_by?: string | null;
  approved_at?: string | null;
  generated_by_provider: string;
}

export interface LessonOut {
  id: string;
  course_id: string;
  kc_id: string;
  kc_key?: string | null;
  kc_name?: string | null;
  title: string;
  slug: string;
  order_index: number;
  active_version_id?: string | null;
  status: string;
  versions: LessonVersionOut[];
}

export interface LearnerProfile {
  id: string;
  user_id: string;
  experience_level: "beginner" | "intermediate" | "advanced";
  preferred_explanation_style: "step_by_step" | "concise" | "visual_analogy" | "code_first";
  preferred_hint_style: "guided_socratic" | "concrete_example" | "error_pointer";
  goals: string;
  daily_target_minutes: number;
  privacy_acknowledged: boolean;
  prior_programming_experience: "none" | "basics" | "oop_familiar" | "experienced";
  sql_familiarity: "none" | "basic_select" | "joins_ddl";
  preferred_language_mode: "en" | "ar" | "bilingual";
  learning_style_pattern: "visual_traces" | "worked_examples" | "trial_and_error" | "conceptual_first";
  help_seeking_pattern: "independent" | "balanced" | "early_hints";
}

export interface LearnerKCState {
  id: string;
  student_id: string;
  course_id: string;
  kc_id: string;
  kc_key: string;
  kc_name: string;
  mastery_status: "not_assessed" | "developing" | "needs_support" | "demonstrated";
  p_mastery: number;
  confidence: number;
  attempts_count: number;
  correct_count: number;
  consecutive_errors: number;
  hint_requests: number;
  last_assessed_at?: string | null;
  override_status?: string | null;
  override_reason?: string | null;
  is_locked: boolean;
}

export interface DiagnosticItem {
  id: string;
  item_type:
    | "multiple_choice"
    | "code_tracing"
    | "error_identification"
    | "code_completion"
    | "practical_task";
  prompt: string;
  code_snippet?: string | null;
  options: string[];
  difficulty: number;
  order_index: number;
  kc_keys: string[];
}

export interface DiagnosticAssessment {
  id: string;
  course_id: string;
  title: string;
  assessment_type: string;
  is_locked: boolean;
  items: DiagnosticItem[];
}

export interface AdaptiveRecommendation {
  id: string;
  student_id: string;
  course_id: string;
  kc_id?: string | null;
  kc_key?: string | null;
  lesson_id?: string | null;
  action: string;
  explanation: string;
  evidence: Record<string, unknown>;
  decision_source: string;
  confidence: number;
  ml_risk_score?: number | null;
  created_at?: string | null;
}

export interface DiagnosticSubmitResult {
  assessment_id: string;
  course_id: string;
  total_score: number;
  correct_count: number;
  total_items: number;
  certain_but_wrong_count?: number;
  item_feedback: Array<{
    item_id: string;
    item_type: string;
    is_correct: boolean;
    score: number;
    confidence?: string | null;
    certain_but_wrong?: boolean;
    misconception_label?: string | null;
    explanation: string;
    kc_keys: string[];
  }>;
  updated_kc_states: LearnerKCState[];
  recommendation: AdaptiveRecommendation;
}

export interface VisualizerClassDiagramNode {
  class: string;
  parent?: string | null;
  implements?: string[];
  fields: Array<{ name: string; type: string; visibility: string }>;
  methods: Array<{ name: string; params: string; return_type: string }>;
}

export interface VisualizerJdbcFlow {
  phase: "getConnection" | "prepareStatement" | "setParam" | "executeUpdate" | "executeQuery" | "resultSet";
  sql?: string;
  params?: Record<string, unknown>;
  rows_affected?: number | null;
}

export type VisualizerAnimationHint =
  | "new_object"
  | "method_call"
  | "sql_pipeline"
  | "jdbc_bind"
  | "inheritance_arrow"
  | "output"
  | "loop"
  | "return"
  | null;

export interface VisualizerStep {
  step: number;
  line: number;
  action: string;
  title_en: string;
  title_ar: string;
  explanation_en: string;
  explanation_ar: string;
  stack_frames: Array<{ frame: string; locals: Record<string, unknown> }>;
  heap_objects: Array<{ id: string; type: string; fields: Record<string, unknown> }>;
  sql_stage: {
    clause: string;
    detail: string;
    columns: string[];
    rows: Array<Record<string, unknown>>;
  } | null;
  stdout: string;
  // OOP / Animation enrichment fields (optional — LLM + deterministic AST)
  inheritance_chain?: string[] | null;
  class_diagram_node?: VisualizerClassDiagramNode | null;
  jdbc_flow?: VisualizerJdbcFlow | null;
  animation_hint?: VisualizerAnimationHint;
}

export interface VisualizerTraceResult {
  language: string;
  trace_source: string;
  error: string | null;
  steps: VisualizerStep[];
}

export interface WeaknessDiagnosticItem {
  kc_id: string;
  kc_key: string;
  kc_name: string;
  mastery_status: string;
  p_mastery: number;
  consecutive_errors: number;
  hint_requests: number;
  ml_struggle_risk: number | null;
  weakness_score: number;
}

export interface WeaknessReport {
  student_id: string;
  course_id: string;
  profile_snapshot: Record<string, string>;
  avg_p_mastery: number;
  objective_completion_pct: number;
  certain_but_wrong_count: number;
  misconceptions: Array<{
    kc_id: string | null;
    kc_name: string;
    label: string;
    occurred_at: string | null;
  }>;
  error_taxonomy: Record<string, number>;
  top_bottlenecks: WeaknessDiagnosticItem[];
  all_kc_diagnostics: WeaknessDiagnosticItem[];
  coaching_summary_en: string;
  coaching_summary_ar: string;
}

export interface RoadmapStep {
  step_index: number;
  kc_id: string;
  kc_key: string;
  kc_name: string;
  kc_description: string;
  difficulty: number;
  prerequisites: string[];
  phase: "locked" | "mastered" | "remediate_now" | "current_focus" | "upcoming_locked_prereq" | "up_next";
  mastery_status: string;
  p_mastery: number;
  ml_struggle_risk: number | null;
  prereqs_met: boolean;
  recommended_modality_en: string;
  recommended_modality_ar: string;
  lesson_id: string | null;
  lesson_title: string | null;
  linked_lab_id: string | null;
  linked_lab_name: string | null;
}

export interface PersonalizedRoadmap {
  course_id: string;
  course_code: string;
  course_title: string;
  language: string;
  pacing_mode: string;
  pacing_label_en: string;
  pacing_label_ar: string;
  weakness_report: WeaknessReport;
  steps: RoadmapStep[];
}

export interface AdaptiveBenchmarkData {
  ml_evaluation: {
    baseline: {
      model_name: string;
      accuracy: number;
      f1_score: number;
      roc_auc: number;
      test_size: number;
      positive_rate: number;
    };
    complex: {
      model_name: string;
      accuracy: number;
      f1_score: number;
      roc_auc: number;
      test_size: number;
      positive_rate: number;
    };
    selected: string;
    feature_columns: string[];
    data_rows: number;
    train_rows: number;
    test_rows: number;
    leakage_check: string;
  } | null;
  architecture_comparison: Array<{
    method: string;
    interpretability: string;
    cold_start: string;
    captures_error_bursts: boolean;
    accuracy_notes: string;
  }>;
  cohort_benchmarks: Array<{
    student_id: string;
    full_name: string;
    email: string;
    avg_p_mastery: number;
    demonstrated_pct: number;
    needs_support_count: number;
    accuracy_pct: number;
    total_attempts: number;
  }>;
  llm_health: Array<Record<string, unknown>>;
  llm_activity_log: Array<Record<string, unknown>>;
}

export interface ArabicLessonResponse {
  lesson_id: string;
  version_id: string;
  language: string;
  provider_used: string;
  ar_content: LessonContentTemplate;
}

export interface VerifyLLMResult {
  ok: boolean;
  provider_used: string;
  latency_ms: number;
  reply: string;
  activity_count: number;
}

export interface TutorAskResponse {
  reply: string;
  policy_enforced: string;
  provider_used: string;
  hint_count: number;
  suggest_reassessment: boolean;
  recommended_action?: string | null;
}

export interface InstructorDashboardData {
  course_id: string;
  course_code: string;
  course_title: string;
  total_students_tracked: number;
  total_learning_events: number;
  error_categories: Record<string, number>;
  objective_coverage: Array<{
    objective_id: string;
    code: string;
    title: string;
    is_required: boolean;
    mapped_kc_count: number;
    evidence_observations: number;
    demonstrated_count: number;
    needs_support_count: number;
    avg_p_mastery: number;
  }>;
  common_difficulties: Array<{
    kc_key: string;
    kc_name: string;
    failure_events: number;
    students_needing_support: number;
    avg_p_mastery: number;
  }>;
  student_progress: Array<{
    student_id: string;
    full_name: string;
    email: string;
    kc_states: Array<{
      kc_id: string;
      kc_key: string;
      kc_name: string;
      mastery_status: string;
      p_mastery: number;
      confidence: number;
      attempts_count: number;
      consecutive_errors: number;
      override_status?: string | null;
      is_locked: boolean;
    }>;
    latest_recommendation: {
      action: string;
      explanation: string;
      decision_source: string;
      confidence: number;
      ml_risk_score?: number | null;
      evidence: Record<string, unknown>;
    } | null;
  }>;
}
