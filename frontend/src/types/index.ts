/**
 * Project types
 */
export interface Project {
  id: string;
  role: string;
  action: string;
  legacy?: boolean;
  name: string;
  path: string;
  video_path: string;
  frame_interval: number;
  created_at: string;
  modified_at: string;
  output_path?: string;
  cache_path?: string;
  steps?: StepStatusMap;
}

export interface StepStatus {
  completed: boolean;
  data_ready: boolean;
  count: number;
  result_model?: BackgroundRemovalModel | 'local';
  result_id?: string;
  source_matches?: boolean;
  can_undo_processing?: boolean;
}

export interface StepStatusMap {
  [key: string]: StepStatus;
}

export interface CreateProjectData {
  role: string;
  action: string;
  video_path: string;
  frame_interval: number;
}

export type LibraryDeleteResult =
  | { success: true }
  | { success: false; code: 'missing' | 'permission' | 'busy' | 'invalid' | 'unsupported' | 'failed'; deletedCount: number };

export interface ProjectRenameResult {
  projects: Project[];
  roles: RoleSummary[];
  idMap: Record<string, string>;
}

export interface PreviewCleanupSummary {
  project_ids: string[];
  frame_count: number;
  bytes: number;
  skipped: number;
  failed: number;
}

export interface RoleSummary {
  name: string;
  projectCount: number;
}

export interface SourceMedia {
  id: string;
  generated_id?: string;
  kind: 'image' | 'video';
  name: string;
  size_bytes: number;
  width: number | null;
  height: number | null;
  duration: number | null;
  imported_at: string;
  url: string;
  thumbnail_url: string;
  edit_revision?: string;
  edit_source_url: string;
  absolute_path?: string;
  generation_layout?: GenerationLayout | null;
}

export interface LegacyMigrationRequest {
  projectId: string;
  targetRole: string;
  targetAction: string;
}

export interface LegacyMigrationResult {
  success: boolean;
  migrated: Array<{
    from: string;
    to: string;
    path: string;
  }>;
  conflicts: Array<{
    projectId: string;
    targetPath: string;
    reason?: string;
  }>;
}

export interface LegacyProjectImportResult {
  success: boolean;
  source: string;
  imported: Array<{ projectId: string; path: string }>;
  skipped: Array<{ projectId: string; reason: string }>;
  failed: Array<{ projectId: string; reason: string }>;
}

/**
 * Frame types
 */
export interface Frame {
  index: number;
  /** 隐藏帧过滤前在步骤输出序列中的位置。 */
  timeline_index?: number;
  name: string;
  path: string;
  filename: string;
  url?: string;
}

export interface FramesResponse {
  success: boolean;
  error?: string;
  frames: Frame[];
  total: number;
  /** 隐藏帧过滤前的完整时间轴长度。 */
  timeline_total?: number;
  page: number;
  page_size: number;
  total_pages: number;
  hidden_count?: number;
  hidden_previews?: HiddenFramePreview[];
}

export interface HiddenFramePreview {
  filename: string;
  timeline_index: number;
  url: string;
}

export interface HiddenFramesResponse {
  success: boolean;
  hidden_frames: string[];
}

/**
 * Video types
 */
export interface VideoInfo {
  success: boolean;
  fps?: number;
  frame_count?: number;
  width?: number;
  height?: number;
  duration?: number;
  duration_formatted?: string;
  error?: string;
}

export interface VideoValidation {
  success: boolean;
  error?: string;
  valid?: boolean;
  errors?: string[];
  warnings?: string[];
  info?: VideoInfo;
}

/**
 * Audio Timeline types
 */
export interface AudioExtractionResult {
  success: boolean;
  source_wav: string;
  source_fps: number;
  total_frames: number;
  error?: string;
}

/**
 * 一个音效片段：从源音频的 Source Region 裁出，放到动画轴的 Placement Frame。
 * 所有坐标均为整数帧索引（Frame-aligned）。
 */
export interface AudioClip {
  name: string;
  srcStartFrame: number;
  srcEndFrame: number;
  placementFrame: number;
}

/**
 * 持久化的音效时间线对象（cache/audio_timeline.json）。
 */
export interface AudioTimeline {
  source_fps: number;
  total_frames: number;
  source_wav: string;
  clips: AudioClip[];
}

export interface AudioTimelineResult {
  source_fps: number;
  total_frames: number;
  source_wav: string;
  clips: AudioClip[];
}

export interface AudioSaveResult {
  success: boolean;
  error?: string;
}

export type BackgroundRemovalModel = 'u2net' | 'birefnet-comfy' | 'birefnet-lite-onnx' | 'ai-layer-split';

export type ModelDownloadSource = 'modelscope' | 'github' | 'huggingface';

export type ModelPhase = 'needs_download' | 'paused' | 'verifying' | 'downloading' | 'initializing' | 'ready' | 'failed';

export type GpuDownloadSource = 'aliyun' | 'huawei' | 'pypi';

export interface GpuCompatibility {
  state: 'compatible' | 'no_nvidia' | 'unsupported' | 'driver' | 'unknown';
  name?: string;
}

export interface GpuRuntimeStatus {
  phase: 'needs_download' | 'downloading' | 'verifying' | 'initializing' | 'paused' | 'ready' | 'failed';
  error: { code: string; message: string } | null;
  total_bytes: number;
  downloaded_bytes?: number;
  source?: GpuDownloadSource;
  gpu_ready?: boolean;
  device?: GpuCompatibility;
}

export interface ModelStatusError {
  code: 'MODEL_DOWNLOAD_FAILED' | 'MODEL_INITIALIZATION_FAILED';
  message: string;
}

export interface ModelStatus {
  model: string;
  phase: ModelPhase;
  downloaded_bytes: number | null;
  total_bytes: number | null;
  error: ModelStatusError | null;
  source?: ModelDownloadSource | null;
}

/**
 * Process types
 */
export interface Step1Params {
  video_path?: string;
  frame_interval: number;
  start_frame: number;
  end_frame: number;
  frame_overrides?: Record<string, number>;
  fps: number;
  processed?: boolean;
  processing_time?: number;  // Processing time in seconds (not persisted)
}

// Step 2: Background removal
export interface Step2Params {
  model?: BackgroundRemovalModel;
  alpha_matting: boolean;        // default true
  alpha_matting_erode_size: number;      // 0-20, default 5
  alpha_matting_background_threshold: number;  // 0-255, default 12
  alpha_matting_foreground_threshold: number;  // 100-250, default 240
  // Alpha refinement (debug/tuning for local models such as BiRefNet)
  alpha_contrast: number;         // 0.5-3.0, 1.0 = model output unchanged
  alpha_threshold: number;        // 0-254, 0 = off
  defringe_enabled: boolean;      // pull edge colors toward opaque interior color
  defringe_px: number;            // defringe band width (0-20 px), default 2
  defringe_amount: number;        // defringe strength (0.0-1.0), default 0.5
  min_foreground_area: number;    // delete smaller isolated blobs (0 = off)
  fill_holes_max_size: number;    // fill interior holes up to this area (0 = off)
  fps: number;                   // Playback fps for preview, default 30
  processed?: boolean;           // whether step 2 has been processed
  active_layer_result?: string;
  source_fingerprint?: string;
  processing_time?: number;      // processing time in seconds
}

export interface EditableFrame {
  image_data_url: string;
  initial_image_data_url?: string | null;
  revision: string;
  width: number;
  height: number;
}

export interface SavedFrameEdit {
  success: boolean;
  path: string;
  revision: string;
}

// Step 3: Post-processing
export interface Step3Params {
  enabled: boolean;              // defaults from the result model until explicitly saved
  // Background color tolerance (1-5); legacy field name retained for saved projects.
  green_intensity: number;       // 1-5, default 3
  feather_radius: number;        // Feather radius (0-10 pixels), default 3
  min_hole_size: number;         // Minimum hole area in pixels (0-500), default 5
  edge_shrink_enabled: boolean;
  edge_shrink_px: number;
  edge_feather_px: number;
  // Alignment parameters
  align_enabled: boolean;        // whether alignment is enabled, default false
  align_h: boolean;              // horizontal centering, default true
  align_v: boolean;              // vertical bottom alignment, default true
  use_padding: boolean;          // use bottom padding, default true
  padding_bottom: number;        // bottom padding pixels (0-50), default 10
  fps: number;                   // Playback fps for preview, default 30
  processed?: boolean;           // whether step 3 has been processed
  processing_time?: number;      // Processing time in seconds (not persisted)
}

// Background color from step 1
export interface BackgroundColor {
  hsv: [number, number, number];
  rgb: [number, number, number];
  sampled_from: string;
}

export type ProcessParams = Step1Params | Step2Params | Step3Params;

export interface TaskStatus {
  execution_device?: 'cpu' | 'gpu';
  gpu_fallback?: { code: string; message: string } | null;
  success: boolean;
  task_id?: string;
  status: 'pending' | 'running' | 'completed' | 'failed' | 'cancelled';
  progress: number;
  current: number;
  total: number;
  step?: number;
  error?: string;
  processing_time?: number;  // Processing time in seconds
}

/**
 * Config types
 */
export interface AppConfig {
  background_models?: BackgroundRemovalModel[];
  language: string;
  theme: string;
  logger_enabled: boolean;
  paid_generation_confirmation_enabled: boolean;
  cli_generation_enabled?: boolean;
  ark_audit_enabled?: boolean;
  ark_audit_available?: boolean;
  project_dir: string;
  logger_config: LoggerConfig;
  seedance: SeedanceSettings;
  processing: ProcessingSettings;
}

/**
 * Local processing defaults. The editor uses these when a project has not
 * saved its own step parameters yet.
 */
export interface ProcessingSettings {
  background_model: BackgroundRemovalModel;
}

export interface LoggerConfig {
  log_dir: string;
  max_log_size_mb: number;
  max_log_files: number;
  auto_cleanup_days: number;
  cleanup_interval_hours: number;
}

/**
 * Seedance public PyWebView contracts. These mirror the redacted dictionaries
 * emitted by backend.api.seedance_api, never the persisted API key.
 */
export type SeedanceModel = 'standard' | 'fast' | 'mini';
/**
 * 请求里携带的模型标识：直连模式是本地短键（SeedanceModel），
 * 平台源是能力清单下发的上游模型 ID。用 `(string & {})` 保留短键的字面量补全，
 * 同时允许任意上游 ID —— 后者必须能原样透传，否则运营上新模型时客户端会先失败。
 */
export type SeedanceModelRef = SeedanceModel | (string & {});
export type SeedanceResolution = '480p' | '720p' | '1080p';
export type SeedanceRatio = 'adaptive' | '16:9' | '1:1' | '4:3';
export type SeedanceDuration = -1 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 | 13 | 14 | 15;
export type SeedanceRemoteStatus =
  | 'submitting'
  | 'submission_unknown'
  | 'queued'
  | 'running'
  | 'cancelling'
  | 'succeeded'
  | 'failed'
  | 'expired'
  | 'cancelled';
export type SeedanceDownloadStatus = 'pending' | 'downloading' | 'downloaded' | 'failed' | 'cleared';
export type SeedanceCacheStatus = 'complete' | 'cleared';

export interface SeedanceCreateRequest {
  first_frame: string;
  last_frame?: string | null;
  prompt?: string;
  model?: SeedanceModelRef;
  resolution?: SeedanceResolution;
  ratio?: SeedanceRatio;
  duration?: SeedanceDuration;
  generate_audio?: boolean;
  return_last_frame?: boolean;
  priority?: number;
  execution_expires_after?: number;
}

export interface SeedanceTaskRequest {
  prompt: string;
  model: SeedanceModel;
  readonly model_id?: string;
  resolution: SeedanceResolution;
  ratio: SeedanceRatio;
  duration: SeedanceDuration;
  generate_audio: boolean;
  return_last_frame: boolean;
  priority: number;
  execution_expires_after: number;
}

export interface SeedanceRegenerationDraft {
  request: SeedanceCreateRequest;
  preview_urls: Record<string, string>;
}

export interface SeedanceTaskError {
  code: string;
  message: string;
  status?: number;
  [key: string]: unknown;
}

export interface SeedanceApiError extends SeedanceTaskError {
  field: string | null;
}

export interface SeedanceSyncStatus {
  state?: 'ok' | 'error' | 'cancelling';
  last_synced_at?: string;
  error?: SeedanceTaskError;
  [key: string]: unknown;
}

export interface SeedanceRemote {
  created_at?: string;
  updated_at?: string;
  usage?: Record<string, unknown>;
  output?: Record<string, unknown>;
  error?: SeedanceTaskError;
  resolution?: string;
  ratio?: string;
  duration?: number;
  fps?: number;
  generate_audio?: boolean;
  return_last_frame?: boolean;
  [key: string]: unknown;
}

export interface SeedanceHandoff {
  project_id: string;
  role: string;
  action: string;
  created_at: string;
}

export interface SeedanceTask {
  local_id: string;
  remote_id: string | null;
  remote_status: SeedanceRemoteStatus;
  sync_status: SeedanceSyncStatus;
  download_status: SeedanceDownloadStatus;
  cache_status: SeedanceCacheStatus;
  protected: boolean;
  request: SeedanceTaskRequest;
  input_urls: Record<string, string>;
  output_urls: Record<string, string>;
  can_open_directory?: boolean;
  file_size_bytes?: number | null;
  created_at: string;
  updated_at: string;
  finished_at: string | null;
  download_url_received_at: string | null;
  elapsed_seconds: number;
  remote: SeedanceRemote;
  error: SeedanceTaskError | null;
  retry_of: string | null;
  handoffs: SeedanceHandoff[];
  /** 生成来源：api-key=直连 Ark；forfuner-ai=平台代生成 */
  source?: string;
}

export interface SeedanceStaleTaskResult {
  stale: true;
}

export type SeedanceTaskLoadResult = SeedanceTask | SeedanceStaleTaskResult | null;

export type ApiKeyProvider = 'volcengine' | 'byteplus';

export interface SeedanceSettings {
  api_key_configured: boolean;
  api_key_provider?: ApiKeyProvider;
  readonly configured_providers?: ApiKeyProvider[];
  cache_dir: string;
  default_model: SeedanceModel;
  readonly default_model_id?: string;
  default_resolution: SeedanceResolution;
  default_ratio: SeedanceRatio;
  default_duration: SeedanceDuration;
  default_generate_audio: boolean;
  default_return_last_frame: boolean;
  default_priority: number;
  default_expires_after: number;
  readonly retention_days: 0;
  readonly last_cleanup_at: null;
}

export type SeedanceSettingsUpdate = Partial<Omit<SeedanceSettings, 'api_key_configured' | 'configured_providers'>> & {
  api_key?: string | null;
};

export interface SeedanceCacheInfo {
  total_bytes: number;
  task_count: number;
  protected_task_count: number;
  clearable_bytes: number;
}

export interface SeedanceCacheCleanResult {
  files_removed: number;
  bytes_released: number;
  tasks_cleared: number;
  protected_tasks_skipped: number;
}

export type SeedanceTaskResult =
  | { success: true; task: SeedanceTask }
  | { success: false; error: SeedanceApiError };
export type SeedanceTaskListResult =
  | { success: true; tasks: SeedanceTask[] }
  | { success: false; error: SeedanceApiError };
export type SeedanceDeleteResult =
  | { success: true }
  | { success: false; error: SeedanceApiError };
export type SeedanceSettingsResult =
  | { success: true; settings: SeedanceSettings }
  | { success: false; error: SeedanceApiError };
export type SeedanceDataResult<T> =
  | { success: true; data: T }
  | { success: false; error: SeedanceApiError };
export type SeedanceHandoffResult =
  | { success: true; project_id: string; task: SeedanceTask }
  | { success: false; error: SeedanceApiError };

/**
 * Storage location settings & migration
 */
export interface StorageSettings {
  /** Persisted config values (relative defaults stay migratable). */
  project_dir: string;
  cache_dir: string;
  /** Resolved absolute display paths. */
  projects_root: string;
  ai_cache_root: string;
}

export type StorageLocationKind = 'project' | 'ai_cache';

export interface StorageMigrationEntry {
  kind: StorageLocationKind;
  source: string;
  target: string;
  file_count: number;
  total_bytes: number;
}

export interface StorageMigrationSummary {
  token: string;
  entries: StorageMigrationEntry[];
}

export interface StorageSettingsDraft {
  project_dir?: string;
  seedance?: SeedanceSettingsUpdate;
  seedream?: SeedreamSettings;
  logger_enabled?: boolean;
  paid_generation_confirmation_enabled?: boolean;
  processing?: ProcessingSettings;
}

export interface StorageApiError {
  code: string;
  message: string;
  stage: string;
}

export type StorageSettingsResult =
  | { success: true; settings: StorageSettings }
  | { success: false; error: StorageApiError };
export type StorageSaveResult =
  | { success: true; migration_required: false }
  | { success: true; migration_required: true; migration: StorageMigrationSummary }
  | { success: false; error: StorageApiError };
export type StorageMigrationResult =
  | { success: true; restart_required: boolean }
  | { success: false; error: StorageApiError };
export type StorageMigrationStateResult =
  | { success: true; restart_required: boolean }
  | { success: false; error: StorageApiError };

export interface StorageMigrationProgress {
  kind: StorageLocationKind;
  copied: number;
  total: number;
}

/**
 * Player types
 */
export interface PlayerState {
  isPlaying: boolean;
  currentIndex: number;
  totalFrames: number;
  zoom: number;
  panX: number;
  panY: number;
  useNearest: boolean;
}

/**
 * Batch Trim types
 */
export interface ProjectTrimStatus {
  projectId: string;
  status: 'available' | 'fallback' | 'unavailable' | 'unchecked';
  hasHolePunched: boolean;
  hasNoBg: boolean;
  frameCount: number;
}

export interface FailedFrame {
  filename: string;
  reason: string;
}

export interface BatchTrimResult {
  projectId: string;
  projectName: string;
  status: 'success' | 'partial' | 'error';
  message: string;
  outputPath?: string;
  frameCount?: number;
  successCount?: number;
  failedCount?: number;
  failedFrames?: FailedFrame[];
  audioClipCount?: number;
  audioSkippedCount?: number;
  audioErrors?: string[];
  globalCropBox?: [number, number, number, number];
}

export interface TrimReference {
  kind: 'seed' | 'frame';
  projectId: string;
  key: string;
}

export interface TrimReferences {
  seeds: Array<{ projectId: string; key: string; actions: string[]; url: string; width: number; height: number }>;
  actions: Array<{ projectId: string; name: string; frames: Array<{ key: string; url: string }> }>;
}

export interface TrimCalibration {
  projectIds: string[];
  reference: TrimReference;
  strength: number;
  skipped: string[];
}

export interface TrimPreview {
  original: string;
  adjusted: string;
}

export interface BatchTrimParams {
  calibration?: TrimCalibration;
  projectIds: string[];
  mode: 'global' | 'individual';
  outputDir: string;
  globalCropBox?: [number, number, number, number];
}

/**
 * Seedream image-generation public PyWebView contracts.
 */
export type SeedreamModel = 'seedream-5.5' | 'pro' | 'flash';
/** 见 SeedanceModelRef：平台源的 model 是上游 ID。 */
export type SeedreamModelRef = SeedreamModel | (string & {});
export type SeedreamResolution = '1K' | '1.5K' | '2K';
export type SeedreamRatio = '1:1' | '16:9' | '9:16' | '4:3' | '3:4';
export type SeedreamAttemptStatus = 'queued' | 'generating' | 'downloading' | 'succeeded' | 'failed' | 'unknown' | 'download_failed';
export type SeedreamBatchStatus = 'generating' | 'completed' | 'partially_complete' | 'failed' | 'unknown';

export interface GenerationLayout {
  source_width: number;
  source_height: number;
  measured_top: number;
  measured_bottom: number;
  measured_height: number;
  target_height: number;
  character_height_ratio: number;
  bottom_distance: number;
  bottom_margin_ratio: number;
  scale: number;
}

export interface SeedreamCreateRequest {
  prompt: string;
  model?: SeedreamModelRef;
  resolution?: SeedreamResolution;
  ratio?: SeedreamRatio;
  count?: number;
  reference_image?: string | null;
  transparent_background?: boolean;
}

export interface SeedreamAttemptRequest {
  prompt: string;
  model: SeedreamModelRef;
  readonly model_id?: string;
  resolution: SeedreamResolution;
  ratio: SeedreamRatio;
  count: number;
  reference_image?: string | null;
  transparent_background?: boolean;
  /** 生成来源：api-key=直连 Ark；forfuner-ai=平台代生成 */
  source?: string;
}

export interface SeedreamApiError {
  code: string;
  message: string;
  field: string | null;
}

export interface SeedreamAttemptError {
  code: string;
  message: string;
  status?: number;
  [key: string]: unknown;
}

export interface SeedreamAttempt {
  local_id: string;
  index: number;
  status: SeedreamAttemptStatus;
  request: SeedreamAttemptRequest;
  response: Record<string, unknown>;
  usage: Record<string, unknown>;
  total_tokens: number | null;
  image_url: string;
  image_width: number | null;
  image_height: number | null;
  local_path: string | null;
  generation_layout?: GenerationLayout | null;
  absolute_path?: string | null;
  has_original_backup?: boolean;
  can_open_directory?: boolean;
  url_expired: boolean;
  created_at: string;
  updated_at: string;
  finished_at: string | null;
  elapsed_seconds: number;
  error: SeedreamAttemptError | null;
}

export interface SeedreamBatch {
  local_id: string;
  request: SeedreamAttemptRequest;
  status: SeedreamBatchStatus;
  sequence: string;
  reference_image_url?: string | null;
  attempts: SeedreamAttempt[];
  created_at: string;
  updated_at: string;
}

export interface SeedreamSettings {
  default_count: number;
  default_model: SeedreamModel;
  readonly default_model_id?: string;
  default_resolution: SeedreamResolution;
  default_ratio: SeedreamRatio;
}

export interface SeedreamHandoffImage {
  local_path: string;
}

export interface SeedreamCharacterResizeResult {
  width: number;
  height: number;
  measured_height: number;
  target_height: number;
  bottom_distance: number;
  scale: number;
  background_color: [number, number, number];
  generation_layout: GenerationLayout;
}

export interface SeedreamCharacterRestoreResult {
  restored: true;
  width: number;
  height: number;
}

export interface SeedreamEraserResult {
  saved: true;
  width: number;
  height: number;
  generation_layout: GenerationLayout | null;
}

export interface SeedreamRegenerationDraft {
  request: SeedreamCreateRequest;
  /** Upstream ID used when restoring a local model into the platform source. */
  model_id?: string;
  reference_image_url?: string | null;
}

export type SeedreamBatchResult =
  | { success: true; batch: SeedreamBatch }
  | { success: false; error: SeedreamApiError };
export type SeedreamBatchListResult =
  | { success: true; batches: SeedreamBatch[] }
  | { success: false; error: SeedreamApiError };
export type SeedreamDeleteResult =
  | { success: true }
  | { success: false; error: SeedreamApiError };
export type SeedreamSettingsResult =
  | { success: true; settings: SeedreamSettings }
  | { success: false; error: SeedreamApiError };
export type SeedreamDataResult<T> =
  | { success: true; data: T }
  | { success: false; error: SeedreamApiError };

export type SeedreamActiveCountResult =
  | { success: true; data: { active_count: number } }
  | { success: false; error: SeedreamApiError };

export type SeedreamExitConfirmResult =
  | { success: true }
  | { success: false; error: SeedreamApiError };

/**
 * 步骤 2 AI 拆层（Seedream 5.5 图层拆分）结果类型。
 * 单帧拆为底图 + 前景层；计费按官方公式逐张像素分档。
 */
export interface LayerSplitRequest {
  image_path: string;
  out_dir: string;
  prompt: string;
  model?: string;
  size?: string;
}

export interface LayerSplitLayerRecord {
  file: string;
  size: string;
  pixels: number;
  z_index: number;
  bounding_box?: { absolute?: number[]; normalized?: number[] };
}

export interface LayerSplitSummary {
  usage: { input_images: number; generated_images: number };
  layers: LayerSplitLayerRecord[];
}

export interface LayerSplitBilling {
  source: string;
  /** 按公式实结的积分（平台为实际扣费口径；自定义 Key 为计费参考）。 */
  settled_credits: number;
  /** 平台实际扣除的积分；自定义 Key 恒为 0。 */
  charged_credits: number;
}

export type LayerSplitResult =
  | { success: true; summary: LayerSplitSummary; billing: LayerSplitBilling }
  | { success: false; error: SeedreamApiError };

export interface PendingLayerBatch {
  batch_id: string;
  created_at?: string;
  retry_frame?: string | null;
  base_result_id?: string | null;
  prompt: string;
  completed_count: number;
  remaining: string[];
  local_frames: string[];
  unknown_frame: string | null;
}

export interface ComparisonResult {
  name?: string;
  local_model?: string;
  available_frames?: string[];
  result_id: string;
  frame_count: number;
  frames: string[];
  source_fingerprint: string | null;
  path: string;
}

export interface LayerResultRecord extends ComparisonResult {
  batch_id: string;
  created_at: string;
  status: 'complete';
  source_fingerprint: string;
  source_matches: boolean;
  restored_from?: string;
}

export interface LayerBatchRecord {
  batch_id: string;
  raw_dir: string;
  source_fingerprint: string;
}

/**
 * 平台可售能力清单（ForFuner AI 源）。
 *
 * 平台源下的模型与参数选项以此为唯一来源，取代客户端预设模型表——
 * 使"能选的"恒等于"平台能卖的"。见 openspec: gen-capabilities。
 */
export interface PlatformModelCapability {
  /** 上游模型标识（如 doubao-seedance-2-0-260128），可直接用于建单 */
  model: string;
  /** 用户在客户端看到的模型名（服务端下发）；为空时回退 model */
  displayName?: string;
  /** 视频：该模型有定价的分辨率档 */
  resolutions?: string[];
  /**
   * 视频：**每个分辨率各自**有定价的时长档。
   *
   * 刻意不是模型级的时长并集——可售单位是"分辨率 × 时长"的组合：
   * 480p 有 4s/5s、720p 只有 4s 时，并集会放出 720p+5s 这种没定价的搭配。
   */
  durationsByResolution?: Record<string, number[]>;
  /** 图片：该模型有定价的尺寸档（1K/1.5K/2K） */
  sizes?: string[];
  /** 是否支持原生 RGBA 透明背景输出（如 Seedream 5.5），由服务端能力清单下发 */
  transparentBackground?: boolean;
}

export interface PlatformCapabilities {
  video: {
    models: PlatformModelCapability[];
    /** 平台固定接受的画面比例枚举（不影响定价） */
    ratios: string[];
  };
  image: {
    models: PlatformModelCapability[];
  };
}

/** 平台源级操作的统一返回信封（与 Seedance/Seedream 的 DataResult 同形）。 */
export type PlatformDataResult<T> =
  | { success: true; data: T }
  | { success: false; error: SeedanceApiError };

/** Stable-release metadata contains no authentication credentials. */
export interface AppUpdateInfo {
  current_version: string;
  latest_version: string;
  release_notes: string;
  release_url: string;
  status: 'available' | 'ignored' | 'up_to_date' | 'error';
  error: '' | 'NETWORK_ERROR' | 'NOT_FOUND_OR_PRIVATE' | 'ACCESS_DENIED' | 'RATE_LIMITED' | 'INVALID_RELEASE';
}

export interface GamSkillsStatus {
  status: 'not_installed' | 'unmanaged' | 'installed' | 'up_to_date' | 'update_available' | 'error';
  source: 'none' | 'other' | 'npx';
  installed_count: number;
  total_count: number;
  outdated: string[];
  error: string;
  can_check: boolean;
  can_install: boolean;
  node_available: boolean;
}

export interface GamSkillsInstallResult {
  success: boolean;
  state: GamSkillsStatus;
}
