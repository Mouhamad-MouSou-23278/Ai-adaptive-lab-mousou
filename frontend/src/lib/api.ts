import axios from "axios";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export const api = axios.create({
  baseURL: API_URL,
  headers: { "Content-Type": "application/json" },
});

api.interceptors.request.use((config) => {
  if (typeof window !== "undefined") {
    const token = localStorage.getItem("token");
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
  }
  return config;
});

export interface User {
  id: string;
  email: string;
  full_name: string;
  role: "instructor" | "student" | "admin";
  is_active: boolean;
}

export interface TemplateManifest {
  template_id: string;
  language: string;
  display_name: string;
  runtime_versions: string[];
  project_structures: string[];
  docker_image: string;
  image_digest: string | null;
  build_command: string | null;
  run_command: string;
  stdin_support: boolean;
  allowed_dependencies: string[];
  database_engine: "postgresql" | null;
  database_image: string | null;
  database_driver: string | null;
  is_builtin: boolean;
  is_active: boolean;
  file_rules: {
    max_files: number;
    max_file_size_bytes: number;
    max_total_size_bytes: number;
    allowed_extensions: string[];
  };
  resource_limits: {
    memory_mb: number;
    cpu_period: number;
    cpu_quota: number;
    pids_limit: number;
    timeout_seconds: number;
    max_output_bytes: number;
  };
  security_policy: {
    no_network: boolean;
    allow_internal_db: boolean;
    read_only_root: boolean;
    writable_tmpfs: string;
    drop_capabilities: string[];
    no_new_privileges: boolean;
    seccomp_profile: string;
    run_as_uid: number;
    run_as_gid: number;
    no_privileged: boolean;
    no_host_mounts: boolean;
  };
  start_file_rules: {
    default_name: string;
    required_extension: string;
    required_content_patterns: string[];
  };
}

export interface TemplateCreateRequest {
  template_id: string;
  language: "java" | "python" | "cpp" | "javascript" | "sql";
  display_name: string;
  runtime_versions: string[];
  project_structures: Array<"single_file" | "multi_file">;
  docker_image: string;
  build_command: string | null;
  run_command: string;
  stdin_support: boolean;
  allowed_dependencies: string[];
  database_engine: "postgresql" | null;
  allowed_extensions: string[];
  default_start_file: string;
  required_extension: string;
  memory_mb: number;
  timeout_seconds: number;
  pids_limit: number;
}

export interface LabConfigRequest {
  course_name: string;
  course_code: string;
  language: string;
  runtime_version: string;
  template_id: string;
  project_structure: "single_file" | "multi_file";
  start_file: string;
  stdin_required: boolean;
  persistent_workspace: boolean;
  dependencies: string[];
  network_access: boolean;
  database_enabled?: boolean;
  database_engine?: "postgresql" | null;
  init_sql?: string | null;
}

export interface LabOut extends LabConfigRequest {
  id: string;
  instructor_id: string;
  status: "draft" | "active" | "archived";
}

export interface ClarificationQuestion {
  id: string;
  field: string;
  question: string;
  type: "select" | "checkbox" | "radio" | "boolean" | "text";
  options: string[];
  placeholder?: string;
}

export interface ValidationResult {
  status: "valid" | "needs_clarification" | "rejected";
  errors: string[];
  warnings: string[];
  clarification_questions: ClarificationQuestion[];
  spec?: Record<string, unknown> | null;
}

export interface LLMConfigResponse {
  proposed_config: Partial<LabConfigRequest> | null;
  clarification_questions: ClarificationQuestion[];
  status: "needs_clarification" | "valid" | "rejected";
  warnings: string[];
  errors: string[];
  spec?: Record<string, unknown> | null;
  provider_used: string;
}

export interface WorkspaceOut {
  id: string;
  student_id: string;
  lab_id: string;
  course_name: string;
  course_code: string;
  template_id: string;
  language: string;
  runtime_version: string;
  start_file: string;
  stdin_required: boolean;
  persistent_workspace: boolean;
  database_enabled: boolean;
  database_engine: string | null;
  db_name: string | null;
  db_user: string | null;
  allowed_extensions: string[];
  max_files: number;
  max_file_size_bytes: number;
  total_size_bytes: number;
}

export interface FileInfo {
  name: string;
  size_bytes: number;
  content: string;
}

export interface DBTableColumn {
  name: string;
  data_type: string;
  is_nullable: boolean;
}

export interface DBTableInfo {
  table_name: string;
  columns: DBTableColumn[];
  row_count: number;
  preview_columns: string[];
  preview_rows: Array<Record<string, unknown>>;
}

export interface DBState {
  enabled?: boolean;
  db_name: string;
  db_user: string;
  db_host?: string;
  db_port?: number;
  tables: DBTableInfo[];
  error?: string | null;
}

export interface SQLStatementResult {
  statement: string;
  command: string;
  columns: string[];
  rows: Array<Record<string, unknown>>;
  row_count: number;
  affected_rows: number;
  truncated: boolean;
  duration_ms: number;
}

export interface ProposedEdit {
  target_file: string;
  action_label: string;
  explanation: string;
  original_code: string;
  proposed_code: string;
}

export interface AIOptimizeImprovement {
  category: "security" | "efficiency" | "clean_code" | string;
  title: string;
  description: string;
}

export interface AIOptimizeResponse {
  summary: string;
  improvements: AIOptimizeImprovement[];
  original_code: string;
  proposed_code: string;
  is_full_file: boolean;
  target_file: string;
  requires_confirmation: boolean;
  provider_used: string;
}

export interface AIAutoFixResponse {
  target_file: string;
  root_cause: string;
  explanation: string;
  security_notes: string;
  original_code: string;
  proposed_code: string;
  context_chars_used: number;
  requires_confirmation: boolean;
  provider_used: string;
}

export interface AIChatResponse {
  reply: string;
  proposed_edit: ProposedEdit | null;
  context_chars_used: number;
  context_budget_chars: number;
  provider_used: string;
}

export async function login(email: string, password: string): Promise<string> {
  const form = new URLSearchParams();
  form.append("username", email);
  form.append("password", password);
  const res = await api.post<{ access_token: string }>("/auth/login", form, {
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
  });
  return res.data.access_token;
}

export async function register(
  email: string,
  password: string,
  full_name: string,
  role: "student" | "instructor"
): Promise<User> {
  const res = await api.post<User>("/auth/register", {
    email,
    password,
    full_name,
    role,
  });
  return res.data;
}

export async function getMe(): Promise<User> {
  const res = await api.get<User>("/auth/me");
  return res.data;
}

export async function getTemplates(): Promise<TemplateManifest[]> {
  const res = await api.get<TemplateManifest[]>("/templates");
  return res.data;
}

export async function getApprovedImages(): Promise<string[]> {
  const res = await api.get<string[]>("/templates/approved-images");
  return res.data;
}

export async function getTemplate(id: string): Promise<TemplateManifest> {
  const res = await api.get<TemplateManifest>(`/templates/${id}`);
  return res.data;
}

export async function createTemplate(payload: TemplateCreateRequest): Promise<TemplateManifest> {
  const res = await api.post<TemplateManifest>("/templates", payload);
  return res.data;
}

export async function deleteTemplate(id: string): Promise<void> {
  await api.delete(`/templates/${id}`);
}

export async function getLabs(): Promise<LabOut[]> {
  const res = await api.get<LabOut[]>("/labs");
  return res.data;
}

export async function createLab(payload: LabConfigRequest): Promise<LabOut> {
  const res = await api.post<LabOut>("/labs", payload);
  return res.data;
}

export async function updateLab(
  id: string,
  payload: Partial<Pick<LabOut, "course_name" | "status" | "stdin_required" | "persistent_workspace" | "init_sql">>
): Promise<LabOut> {
  const res = await api.put<LabOut>(`/labs/${id}`, payload);
  return res.data;
}

export async function deleteLab(id: string): Promise<void> {
  await api.delete(`/labs/${id}`);
}

export async function validateLabConfig(payload: LabConfigRequest): Promise<ValidationResult> {
  const res = await api.post<ValidationResult>("/labs/validate", payload);
  return res.data;
}

export async function extractConfig(
  prompt: string,
  currentConfig?: Partial<LabConfigRequest>,
  clarificationAnswers?: Record<string, string | string[]>
): Promise<LLMConfigResponse> {
  const res = await api.post<LLMConfigResponse>("/labs/extract-config", {
    prompt,
    current_config: currentConfig,
    clarification_answers: clarificationAnswers,
  });
  return res.data;
}

export async function getWorkspaces(): Promise<WorkspaceOut[]> {
  const res = await api.get<WorkspaceOut[]>("/workspaces");
  return res.data;
}

export async function createWorkspace(lab_id: string): Promise<WorkspaceOut> {
  const res = await api.post<WorkspaceOut>("/workspaces", { lab_id });
  return res.data;
}

export async function getWorkspace(id: string): Promise<WorkspaceOut> {
  const res = await api.get<WorkspaceOut>(`/workspaces/${id}`);
  return res.data;
}

export async function getWorkspaceDbState(id: string): Promise<DBState> {
  const res = await api.get<DBState>(`/workspaces/${id}/db/state`);
  return res.data;
}

export async function resetWorkspaceDb(id: string): Promise<{ reset: boolean; init_error: string | null; state: DBState }> {
  const res = await api.post<{ reset: boolean; init_error: string | null; state: DBState }>(
    `/workspaces/${id}/db/reset`
  );
  return res.data;
}

export async function getWorkspaceFiles(id: string): Promise<FileInfo[]> {
  const res = await api.get<FileInfo[]>(`/workspaces/${id}/files`);
  return res.data;
}

export async function createFile(id: string, name: string, content = ""): Promise<FileInfo> {
  const res = await api.post<FileInfo>(`/workspaces/${id}/files`, { name, content });
  return res.data;
}

export async function updateFile(id: string, filename: string, content: string): Promise<FileInfo> {
  const res = await api.put<FileInfo>(`/workspaces/${id}/files/${encodeURIComponent(filename)}`, {
    content,
  });
  return res.data;
}

export async function renameFile(
  id: string,
  filename: string,
  newName: string
): Promise<FileInfo> {
  const res = await api.patch<FileInfo>(
    `/workspaces/${id}/files/${encodeURIComponent(filename)}`,
    { new_name: newName }
  );
  return res.data;
}

export async function deleteFile(id: string, filename: string): Promise<void> {
  await api.delete(`/workspaces/${id}/files/${encodeURIComponent(filename)}`);
}

export async function explainCompilerError(
  id: string,
  filename: string,
  diagnostics: Array<{ file: string; line: number | null; column: number | null; message: string; severity: string }>
): Promise<string> {
  const res = await api.post<{ explanation: string }>(`/workspaces/${id}/explain-error`, {
    filename,
    diagnostics,
  });
  return res.data.explanation;
}

export async function aiExplainSelection(
  workspaceId: string,
  filename: string,
  selection: string,
  question?: string,
  languageMode?: "en" | "ar" | "bilingual"
): Promise<{ explanation: string; provider_used: string }> {
  const res = await api.post<{ explanation: string; provider_used: string }>(
    `/workspaces/${workspaceId}/ai/explain`,
    { filename, selection, question, language_mode: languageMode || "en" }
  );
  return res.data;
}

export async function aiOptimizeSelection(
  workspaceId: string,
  filename: string,
  selection: string,
  focus: string[] = ["security", "efficiency", "clean_code"]
): Promise<AIOptimizeResponse> {
  const res = await api.post<AIOptimizeResponse>(
    `/workspaces/${workspaceId}/ai/optimize`,
    { filename, selection, focus }
  );
  return res.data;
}

export async function aiAutoFix(
  workspaceId: string,
  payload: {
    active_file: string;
    diagnostics: Array<{ file: string; line: number | null; column: number | null; message: string; severity: string }>;
    terminal_stdout: string;
    terminal_stderr: string;
    sql_error?: string | null;
  }
): Promise<AIAutoFixResponse> {
  const res = await api.post<AIAutoFixResponse>(`/workspaces/${workspaceId}/ai/auto-fix`, payload);
  return res.data;
}

export async function aiChat(
  workspaceId: string,
  payload: {
    message: string;
    selected_files: string[];
    active_file?: string | null;
    selection?: string | null;
    include_terminal: boolean;
    terminal_stdout: string;
    terminal_stderr: string;
    diagnostics: Array<{ file: string; line: number | null; column: number | null; message: string; severity: string }>;
    sql_error?: string | null;
    history: Array<{ role: string; content: string }>;
    language_mode?: string;
  }
): Promise<AIChatResponse> {
  const res = await api.post<AIChatResponse>(`/workspaces/${workspaceId}/ai/chat`, payload);
  return res.data;
}


// ── Adaptive Learning System API Client ────────────────────────────────────────

export * from "./adaptiveTypes";

import type {
  AdaptiveBenchmarkData,
  AdaptiveRecommendation,
  ArabicLessonResponse,
  BlueprintCreatePayload,
  CourseBlueprint,
  DiagnosticAssessment,
  DiagnosticSubmitResult,
  InstructorDashboardData,
  LearnerKCState,
  LearnerProfile,
  LessonContentTemplate,
  LessonOut,
  PersonalizedRoadmap,
  TutorAskResponse,
  VerifyLLMResult,
  VisualizerTraceResult,
  WeaknessReport,
} from "./adaptiveTypes";

export async function getCourses(): Promise<CourseBlueprint[]> {
  const res = await api.get<CourseBlueprint[]>("/courses/");
  return res.data;
}

export async function getCourse(courseId: string): Promise<CourseBlueprint> {
  const res = await api.get<CourseBlueprint>(`/courses/${courseId}`);
  return res.data;
}

export async function createCourseBlueprint(
  payload: BlueprintCreatePayload
): Promise<CourseBlueprint> {
  const res = await api.post<CourseBlueprint>("/courses/", payload);
  return res.data;
}

export async function proposeCourseBlueprint(payload: {
  description: string;
  language: "java" | "python" | "cpp" | "javascript" | "sql";
  course_code?: string;
}): Promise<{ proposal: BlueprintCreatePayload; provider_used: string }> {
  const res = await api.post<{ proposal: BlueprintCreatePayload; provider_used: string }>(
    "/courses/propose",
    payload
  );
  return res.data;
}

export async function mapLabToKcs(
  labId: string,
  kcIds: string[]
): Promise<{ mapped: Array<{ lab_id: string; kc_id: string }> }> {
  const res = await api.post<{ mapped: Array<{ lab_id: string; kc_id: string }> }>(
    `/labs/${labId}/kc-mapping`,
    { kc_ids: kcIds }
  );
  return res.data;
}

export async function getCourseLessons(courseId: string): Promise<LessonOut[]> {
  const res = await api.get<LessonOut[]>(`/courses/${courseId}/lessons`);
  return res.data;
}

export async function getCourseLesson(courseId: string, lessonId: string): Promise<LessonOut> {
  const res = await api.get<LessonOut>(`/courses/${courseId}/lessons/${lessonId}`);
  return res.data;
}

export async function generateOrCreateLesson(
  courseId: string,
  payload: {
    course_id: string;
    kc_id: string;
    title: string;
    include_sql?: boolean;
    manual_content?: LessonContentTemplate | null;
  }
): Promise<LessonOut> {
  const res = await api.post<LessonOut>(`/courses/${courseId}/lessons/generate`, payload);
  return res.data;
}

export async function approveLessonVersion(
  courseId: string,
  lessonId: string,
  versionId: string
): Promise<LessonOut> {
  const res = await api.post<LessonOut>(
    `/courses/${courseId}/lessons/${lessonId}/versions/${versionId}/approve`
  );
  return res.data;
}

export async function getLearnerProfile(): Promise<LearnerProfile> {
  const res = await api.get<LearnerProfile>("/learners/me/profile");
  return res.data;
}

export async function updateLearnerProfile(
  payload: Omit<LearnerProfile, "id" | "user_id">
): Promise<LearnerProfile> {
  const res = await api.put<LearnerProfile>("/learners/me/profile", payload);
  return res.data;
}

export async function joinCourse(courseId: string): Promise<{ message: string; course_id: string; kc_count: number }> {
  const res = await api.post<{ message: string; course_id: string; kc_count: number }>(
    `/learners/me/courses/${courseId}/join`
  );
  return res.data;
}

export async function getCourseState(courseId: string): Promise<{
  course_id: string;
  student_id: string;
  kc_states: LearnerKCState[];
}> {
  const res = await api.get<{
    course_id: string;
    student_id: string;
    kc_states: LearnerKCState[];
  }>(`/learners/me/courses/${courseId}/state`);
  return res.data;
}

export async function getCourseDiagnostic(courseId: string): Promise<DiagnosticAssessment> {
  const res = await api.get<DiagnosticAssessment>(`/courses/${courseId}/diagnostic`);
  return res.data;
}

export async function submitAssessment(
  assessmentId: string,
  answers: Array<{ item_id: string; response: string; confidence?: "guessing" | "fairly_sure" | "certain" }>
): Promise<DiagnosticSubmitResult> {
  const res = await api.post<DiagnosticSubmitResult>(`/assessments/${assessmentId}/submit`, {
    answers,
  });
  return res.data;
}

export async function recordLearningEvent(payload: {
  verb: string;
  object_type: string;
  object_id: string;
  course_id?: string;
  kc_id?: string;
  workspace_id?: string;
  result_success?: boolean;
  result_score?: number;
  error_category?: string;
}): Promise<{ id: string; occurred_at: string }> {
  const res = await api.post<{ id: string; occurred_at: string }>("/events/", payload);
  return res.data;
}

export async function getAdaptiveRecommendation(courseId: string): Promise<AdaptiveRecommendation> {
  const res = await api.get<AdaptiveRecommendation>(`/courses/${courseId}/recommendation`);
  return res.data;
}

export async function askPersonalTutor(payload: {
  course_id?: string;
  kc_id?: string;
  lesson_id?: string;
  mode: "hint" | "explain" | "alternative_explanation" | "debugging" | "reassess_check";
  question: string;
  code_snippet?: string;
  recent_error?: string;
  target_language?: string;
}): Promise<TutorAskResponse> {
  const res = await api.post<TutorAskResponse>("/assistant/ask", payload);
  return res.data;
}

export async function getInstructorDashboard(courseId: string): Promise<InstructorDashboardData> {
  const res = await api.get<InstructorDashboardData>(`/instructor/courses/${courseId}/dashboard`);
  return res.data;
}

export async function applyTeacherOverride(
  courseId: string,
  payload: {
    student_id: string;
    kc_id: string;
    forced_action?: string;
    forced_mastery_status?: string;
    locked?: boolean;
    reason: string;
    require_reassessment?: boolean;
  }
): Promise<{ override_id: string; updated_recommendation: AdaptiveRecommendation }> {
  const res = await api.post<{ override_id: string; updated_recommendation: AdaptiveRecommendation }>(
    `/instructor/courses/${courseId}/overrides`,
    payload
  );
  return res.data;
}

export async function getLlmHealth(): Promise<{ providers: Array<Record<string, unknown>> }> {
  const res = await api.get<{ providers: Array<Record<string, unknown>> }>("/llm/health");
  return res.data;
}

export async function getAdaptiveRoadmap(
  courseId: string,
  studentId?: string
): Promise<PersonalizedRoadmap> {
  const res = await api.get<PersonalizedRoadmap>(`/courses/${courseId}/roadmap`, {
    params: studentId ? { student_id: studentId } : undefined,
  });
  return res.data;
}

export async function getAdaptiveWeaknesses(
  courseId: string,
  studentId?: string
): Promise<WeaknessReport> {
  const res = await api.get<WeaknessReport>(`/courses/${courseId}/weaknesses`, {
    params: studentId ? { student_id: studentId } : undefined,
  });
  return res.data;
}

export async function getAdaptiveBenchmark(courseId?: string): Promise<AdaptiveBenchmarkData> {
  const res = await api.get<AdaptiveBenchmarkData>("/adaptive/benchmark", {
    params: courseId ? { course_id: courseId } : undefined,
  });
  return res.data;
}

export async function traceCodeExecution(payload: {
  language: string;
  code: string;
  sql_query?: string | null;
  workspace_id?: string | null;
  target_language?: string;
  files?: Record<string, string> | null;
}): Promise<VisualizerTraceResult> {
  const res = await api.post<VisualizerTraceResult>("/visualizer/trace", payload);
  return res.data;
}

export async function getCourseLessonArabic(
  courseId: string,
  lessonId: string
): Promise<ArabicLessonResponse> {
  const res = await api.get<ArabicLessonResponse>(
    `/courses/${courseId}/lessons/${lessonId}/arabic`
  );
  return res.data;
}

export async function verifyLiveLlm(prompt?: string): Promise<VerifyLLMResult> {
  const res = await api.post<VerifyLLMResult>("/llm/verify", {
    prompt: prompt || "What is banana purple seven in Java programming?",
  });
  return res.data;
}
