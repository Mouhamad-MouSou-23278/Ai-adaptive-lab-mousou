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
  item_feedback: Array<{
    item_id: string;
    item_type: string;
    is_correct: boolean;
    score: number;
    explanation: string;
    kc_keys: string[];
  }>;
  updated_kc_states: LearnerKCState[];
  recommendation: AdaptiveRecommendation;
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
