/**
 * PyWebView API types
 */
import type {
  Project,
  SeedanceTask,
  SeedreamBatch,
  RoleSummary,
  ProjectRenameResult,
  LibraryDeleteResult,
  PreviewCleanupSummary,
  LegacyMigrationRequest,
  LegacyMigrationResult,
  LegacyProjectImportResult,
  FramesResponse,
  EditableFrame,
  SavedFrameEdit,
  HiddenFramesResponse,
  VideoInfo,
  VideoValidation,
  TaskStatus,
  ModelDownloadSource,
  GpuCompatibility,
  GpuDownloadSource,
  GpuRuntimeStatus,
  Step1Params,
  Step2Params,
  Step3Params,
  AppConfig,
  AppUpdateInfo,
  GamSkillsStatus,
  GamSkillsInstallResult,
  ModelStatus,
  ProjectTrimStatus,
  BatchTrimResult,
  BatchTrimParams,
  TrimReferences,
  TrimCalibration,
  TrimPreview,
  SeedanceCreateRequest,
  SeedanceRegenerationDraft,
  SeedanceTaskResult,
  SeedanceTaskListResult,
  SeedanceDeleteResult,
  SeedanceHandoffResult,
  ApiKeyProvider,
  SeedanceSettings,
  SeedanceSettingsUpdate,
  SeedanceSettingsResult,
  SeedanceDataResult,
  SeedanceCacheInfo,
  SeedanceCacheCleanResult,
  GenerationLayout,
  StorageSettingsDraft,
  StorageSettingsResult,
  StorageSaveResult,
  StorageMigrationResult,
  StorageMigrationStateResult,
} from './index';

/**
 * Extended Window interface for PyWebView
 */
export interface PyWebViewWindow extends Window {
  pywebview?: {
    api: {
      save_cli_generation_enabled: (enabled: boolean, confirmed: boolean) => Promise<{ success: boolean; cli_generation_enabled?: boolean }>;
      agent_validate_draft: (kind: string, values: Record<string, unknown>) => Promise<{ success: boolean; draft?: Record<string, unknown>; error?: string }>;
      agent_submit_generation: (request_id: string, source: string) => Promise<{ success: boolean; task?: SeedanceTask; batch?: SeedreamBatch; error?: { code: string } }>;
      agent_acknowledge: (request_id: string, result: { ok: boolean; data?: unknown; error?: string }) => Promise<boolean>;
      // Project API
      get_projects: () => Promise<Project[]>;
      get_roles: () => Promise<RoleSummary[]>;
      get_project: (project_id: string) => Promise<Project | null>;
      get_preview_cleanup_plan: (created_from: string, created_to: string) => Promise<PreviewCleanupSummary>;
      clean_project_preview_frames: (created_from: string, created_to: string, project_ids: string[]) => Promise<PreviewCleanupSummary>;
      create_project: (role: string, action: string, video_path: string, frame_interval: number, strict_names?: boolean) => Promise<Project>;
      trash_library_item?: (kind: 'project' | 'role', identifier: string) => Promise<LibraryDeleteResult>;
      delete_project: (project_id: string) => Promise<boolean>;
      delete_role: (role: string) => Promise<boolean>;
      rename_role: (role: string, new_name: string) => Promise<ProjectRenameResult>;
      rename_project: (project_id: string, new_name: string) => Promise<ProjectRenameResult>;
      update_project: (project_id: string, data: Partial<Project>) => Promise<Project>;
      migrate_legacy_projects: (migrations: LegacyMigrationRequest[] | string) => Promise<LegacyMigrationResult>;
      import_legacy_project_directory: (source_directory: string) => Promise<LegacyProjectImportResult>;

      // Video API
      get_video_info: (video_path: string) => Promise<VideoInfo>;
      validate_video: (video_path: string) => Promise<VideoValidation>;

      // Frame API
      get_frames: (project_id: string, step: number, page?: number, page_size?: number, use_cache?: boolean, rebuild_preview?: boolean) => Promise<FramesResponse>;
      get_editable_frame: (project_id: string, filename: string, step?: number) => Promise<EditableFrame>;
      save_frame_edit: (project_id: string, filename: string, image_data_url: string, revision: string, step?: number) => Promise<SavedFrameEdit>;
      get_frame_image: (frame_path: string, strict?: boolean) => Promise<string>;
      get_frame_thumbnail: (frame_path: string, size?: number) => Promise<string>;
      get_frame_url: (frame_path: string) => Promise<string>;
      get_hidden_frames: (project_id: string) => Promise<string[]>;
      set_frame_hidden: (project_id: string, filename: string, hidden: boolean) => Promise<HiddenFramesResponse>;
      restore_hidden_frames: (project_id: string) => Promise<HiddenFramesResponse>;

      // Process API
      start_processing: (project_id: string, step: number, params: Record<string, unknown>) => Promise<string>;
      reset_post_processing: (project_id: string) => Promise<boolean>;
      undo_post_processing: (project_id: string) => Promise<boolean>;
      get_task_status: (task_id: string) => Promise<TaskStatus>;
      cancel_task: (task_id: string) => Promise<boolean>;
      get_step_params: (project_id: string, step: number) => Promise<Step1Params | Step2Params | Step3Params>;
      save_step_params: (project_id: string, step: number, params: Record<string, unknown>) => Promise<boolean>;
      get_background_color: (project_id: string) => Promise<{ hsv: [number, number, number]; rgb: [number, number, number]; sampled_from: string } | null>;
      get_model_status: (model: string) => Promise<ModelStatus>;
      get_gpu_runtime_status: () => Promise<GpuRuntimeStatus>;
      detect_gpu_compatibility: () => Promise<GpuCompatibility>;
      prepare_gpu_runtime: (model: string, source?: GpuDownloadSource | 'tuna') => Promise<GpuRuntimeStatus>;
      cancel_gpu_runtime_prepare: () => Promise<GpuRuntimeStatus>;
      preload_model: (model: string, source?: ModelDownloadSource | null) => Promise<ModelStatus>;
      retry_model: (model: string, source?: ModelDownloadSource | null) => Promise<ModelStatus>;
      cancel_model_download: (model: string) => Promise<ModelStatus>;

      // Config API
      get_config: () => Promise<AppConfig>;
      save_config: (config: AppConfig) => Promise<boolean>;
      save_ark_audit_enabled: (enabled: boolean) => Promise<{ success: boolean; ark_audit_enabled?: boolean }>;

      // Storage settings & migration API
      storage_get_settings: () => Promise<StorageSettingsResult>;
      storage_save_settings: (draft: StorageSettingsDraft) => Promise<StorageSaveResult>;
      storage_execute_migration: (token: string) => Promise<StorageMigrationResult>;
      storage_migration_state: () => Promise<StorageMigrationStateResult>;

      // App lifecycle API
      request_app_restart: () => Promise<{ success: boolean; restart_requested?: boolean; error?: string }>;
      close_app: () => Promise<{ success: boolean; close_requested?: boolean; error?: string }>;
      get_available_sizes: () => Promise<number[]>;

      // System API
      select_video_file: () => Promise<string | null>;
      select_directory: () => Promise<string | null>;
      open_project_folder: (project_path: string) => Promise<boolean>;
      get_app_version: () => Promise<string>;
      check_app_update: () => Promise<AppUpdateInfo>;
      get_gam_skills_status: (agent?: string, checkUpdates?: boolean) => Promise<GamSkillsStatus>;
      install_gam_skills: (agent?: string) => Promise<GamSkillsInstallResult>;
      get_gam_skills_updates: () => Promise<Record<string, GamSkillsStatus>>;
      ignore_app_update: (version: string) => Promise<boolean>;
      open_app_update: () => Promise<boolean>;
      open_github_repository: () => Promise<boolean>;
      /** Open an isolated landing page with the session token in the URL fragment. */
      open_subscription_window: (url: string) => Promise<boolean>;
      invalidate_us_subscription_windows?: () => Promise<boolean>;

      // Batch Trim API
      check_projects_for_trim: (project_ids: string[]) => Promise<ProjectTrimStatus[]>;
      get_trim_references: (projectIds: string[]) => Promise<TrimReferences>;
      preview_trim_color: (projectId: string, filename: string, options: TrimCalibration) => Promise<TrimPreview>;
      execute_batch_trim: (params: BatchTrimParams) => Promise<BatchTrimResult[]>;

      // Seedance API
      seedance_select_image_file: () => Promise<string | null>;
      seedance_get_editable_image: (source_path: string) => Promise<SeedanceDataResult<{
        image_data_url: string;
        edit_source_data_url: string;
        width: number;
        height: number;
        generation_layout: GenerationLayout | null;
      }>>;
      seedance_save_edited_image: (
        source_path: string,
        image_data_url: string,
        edit_source_data_url: string,
        generation_layout: GenerationLayout | null
      ) => Promise<SeedanceDataResult<{
        path: string;
        width: number;
        height: number;
        generation_layout: GenerationLayout | null;
      }>>;
      seedance_save_video: (local_id: string) => Promise<SeedanceDataResult<{ saved: boolean; path?: string }>>;
      seedance_create_task: (request: SeedanceCreateRequest) => Promise<SeedanceTaskResult>;
      seedance_validate_request: (request: SeedanceCreateRequest) => Promise<SeedanceDataResult<{ valid: true }>>;
      seedance_list_tasks: () => Promise<SeedanceTaskListResult>;
      seedance_get_task: (local_id: string) => Promise<SeedanceTaskResult>;
      seedance_get_regeneration_draft: (local_id: string) => Promise<SeedanceDataResult<SeedanceRegenerationDraft>>;
      seedance_cancel_task: (local_id: string) => Promise<SeedanceTaskResult>;
      seedance_retry_task: (local_id: string) => Promise<SeedanceTaskResult>;
      seedance_retry_download: (local_id: string) => Promise<SeedanceTaskResult>;
      seedance_continue_task: (local_id: string) => Promise<SeedanceTaskResult>;
      seedance_delete_task: (local_id: string, allow_protected?: boolean) => Promise<SeedanceDeleteResult>;
      seedance_handoff: (local_id: string, role: string, action: string) => Promise<SeedanceHandoffResult>;
      seedance_get_settings: () => Promise<SeedanceSettings>;
      seedance_save_settings: (settings: SeedanceSettingsUpdate) => Promise<SeedanceSettingsResult>;
      seedance_test_connection: (api_key?: string, api_key_provider?: ApiKeyProvider) => Promise<SeedanceDataResult<{ configured: true }>>;
      seedance_cache_status: () => Promise<SeedanceDataResult<SeedanceCacheInfo>>;
      seedance_clean_cache: (older_than_days?: number) => Promise<SeedanceDataResult<SeedanceCacheCleanResult>>;

      // Credential Crypto (记住账号密码, DPAPI 加密)
      encrypt_credential: (plaintext: string) => Promise<string>;
      decrypt_credential: (ciphertext: string) => Promise<string>;
    };
  };
}
