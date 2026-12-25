/**
 * API client for PyWebView backend
 * Provides typed access to Python backend functions
 */
import { platformReady, session } from '@/region';
import type { PyWebViewWindow } from '@/types/api';
import type {
  PlatformLayerSplitCapabilitiesData,
  PlatformLayerSplitQuoteData,
} from '@/composables/usePlatformLayerSplit';
import type {
  Project,
  CreateProjectData,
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
  Step1Params,
  Step2Params,
  Step3Params,
  AppConfig,
  AppUpdateInfo,
  GamSkillsStatus,
  GamSkillsInstallResult,
  BackgroundColor,
  ModelStatus,
  GpuCompatibility,
  GpuDownloadSource,
  GpuRuntimeStatus,
  ModelDownloadSource,
  ProjectTrimStatus,
  BatchTrimParams,
  TrimReferences,
  TrimCalibration,
  TrimPreview,
  BatchTrimResult,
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
  SeedreamCreateRequest,
  SeedreamBatchResult,
  SeedreamBatchListResult,
  SeedreamDeleteResult,
  SeedreamSettings,
  SeedreamSettingsResult,
  SeedreamDataResult,
  SeedreamHandoffImage,
  SeedreamCharacterResizeResult,
  SeedreamCharacterRestoreResult,
  LayerSplitRequest,
  LayerSplitResult,
  LayerSplitSummary,
  LayerSplitBilling,
  LayerBatchRecord,
  ComparisonResult,
  LayerResultRecord,
  PendingLayerBatch,
  SeedreamEraserResult,
  SeedreamRegenerationDraft,
  SeedreamActiveCountResult,
  SeedreamExitConfirmResult,
  AudioExtractionResult,
  AudioTimelineResult,
  AudioSaveResult,
  AudioClip,
  StorageSettingsDraft,
  StorageSettingsResult,
  StorageSaveResult,
  StorageMigrationResult,
  StorageMigrationStateResult,
  PlatformCapabilities,
  PlatformDataResult,
  SourceMedia,
} from '@/types';

declare const window: PyWebViewWindow;

type PyWebViewApi = NonNullable<PyWebViewWindow['pywebview']>['api'];

/**
 * Wait for PyWebView API to be ready
 */
function waitForPyWebView(): Promise<PyWebViewApi> {
  return new Promise((resolve) => {
    // PyWebView injects an empty api object before registering its methods.
    if (typeof window.pywebview?.api.get_app_version === 'function') {
      resolve(window.pywebview.api);
    } else {
      window.addEventListener('pywebviewready', () => {
        if (window.pywebview?.api) {
          resolve(window.pywebview.api);
        }
      }, { once: true });
    }
  });
}

/**
 * Get PyWebView API instance (waits for ready)
 */
async function getApi() {
  const api = await waitForPyWebView();
  if (!api) {
    throw new Error('PyWebView API not available');
  }
  return api;
}

async function callApi<T>(
  snakeName: string,
  camelName: string,
  ...args: unknown[]
): Promise<T> {
  const epoch = session.value;
  const platform = args.includes('forfuner-ai') || snakeName === 'get_platform_capabilities'
    || snakeName.includes('_quote_');
  const api = await getApi();
  if (platform && (epoch !== session.value || platformReady.value === false)) {
    throw new Error('Platform session unavailable');
  }
  const apiObject = api as unknown as Record<string, (...args: unknown[]) => Promise<T>>;
  const method = apiObject[snakeName] ?? apiObject[camelName];

  if (!method) {
    throw new Error(`PyWebView API method not available: ${snakeName}/${camelName}`);
  }

  const result = await method(...args);
  if (epoch !== session.value && (platform || /^seed(ance|ream)_(list|get_task|get_batch)/.test(snakeName))) {
    throw new Error('Session changed');
  }
  return result;
}

/**
 * Check if PyWebView API is available (synchronous check)
 */
export function isApiAvailable(): boolean {
  return typeof window.pywebview?.api.get_app_version === 'function';
}

/**
 * Project API
 */
export const projectApi = {
  async getProjects(): Promise<Project[]> {
    return callApi<Project[]>('get_projects', 'getProjects');
  },

  async getRoles(): Promise<RoleSummary[]> {
    return callApi<RoleSummary[]>('get_roles', 'getRoles');
  },

  async getProject(projectId: string): Promise<Project | null> {
    return callApi<Project | null>('get_project', 'getProject', projectId);
  },

  async getPreviewCleanupPlan(createdFrom: string, createdTo: string): Promise<PreviewCleanupSummary> {
    return callApi<PreviewCleanupSummary>('get_preview_cleanup_plan', 'getPreviewCleanupPlan', createdFrom, createdTo);
  },

  async cleanPreviewFrames(createdFrom: string, createdTo: string, projectIds: string[]): Promise<PreviewCleanupSummary> {
    return callApi<PreviewCleanupSummary>('clean_project_preview_frames', 'cleanPreviewFrames', createdFrom, createdTo, projectIds);
  },

  async createProject(data: CreateProjectData): Promise<Project> {
    return callApi<Project>(
      'create_project',
      'createProject',
      data.role,
      data.action,
      data.video_path,
      data.frame_interval,
      true // Require explicit names for new projects, even on the local-file path.
    );
  },

  async deleteLibraryItem(kind: 'project' | 'role', identifier: string): Promise<LibraryDeleteResult> {
    const bridge = await getApi();
    // Older deletion endpoints can permanently erase files. Never fall back to them.
    if (!bridge.trash_library_item) return { success: false, code: 'unsupported', deletedCount: 0 };
    return bridge.trash_library_item(kind, identifier);
  },

  async renameRole(role: string, newName: string): Promise<ProjectRenameResult> {
    return callApi<ProjectRenameResult>('rename_role', 'renameRole', role, newName);
  },

  async renameProject(projectId: string, newName: string): Promise<ProjectRenameResult> {
    return callApi<ProjectRenameResult>('rename_project', 'renameProject', projectId, newName);
  },

  async updateProject(projectId: string, data: Partial<Project>): Promise<Project> {
    return callApi<Project>('update_project', 'updateProject', projectId, data);
  },

  async migrateLegacyProjects(migrations: LegacyMigrationRequest[] | string = 'Unknown'): Promise<LegacyMigrationResult> {
    return callApi<LegacyMigrationResult>('migrate_legacy_projects', 'migrateLegacyProjects', migrations);
  },

  async importLegacyProjectDirectory(sourceDirectory: string): Promise<LegacyProjectImportResult> {
    return callApi<LegacyProjectImportResult>(
      'import_legacy_project_directory',
      'importLegacyProjectDirectory',
      sourceDirectory
    );
  }
};

/**
 * Video API
 */
export const videoApi = {
  async getVideoInfo(videoPath: string): Promise<VideoInfo> {
    return callApi<VideoInfo>('get_video_info', 'getVideoInfo', videoPath);
  },

  async validateVideo(videoPath: string): Promise<VideoValidation> {
    return callApi<VideoValidation>('validate_video', 'validateVideo', videoPath);
  }
};

/**
 * Frame API
 */
export const frameApi = {
  async getFrames(
    projectId: string,
    step: number,
    page: number = 1,
    pageSize: number = 50,
    useCache: boolean = true,
    rebuildPreview: boolean = false,
  ): Promise<FramesResponse> {
    return callApi<FramesResponse>('get_frames', 'getFrames', projectId, step, page, pageSize, useCache,
      ...(rebuildPreview ? [true] : []));
  },

  async getEditableFrame(projectId: string, filename: string, step: number = 3): Promise<EditableFrame> {
    return callApi<EditableFrame>('get_editable_frame', 'getEditableFrame', projectId, filename, step);
  },

  async saveFrameEdit(projectId: string, filename: string, imageDataUrl: string, revision: string, step: number = 3): Promise<SavedFrameEdit> {
    return callApi<SavedFrameEdit>('save_frame_edit', 'saveFrameEdit', projectId, filename, imageDataUrl, revision, step);
  },

  async getFrameImage(framePath: string, strict = false): Promise<string> {
    return callApi<string>('get_frame_image', 'getFrameImage', framePath, ...(strict ? [true] : []));
  },

  async getFrameThumbnail(framePath: string, size: number = 128): Promise<string> {
    return callApi<string>('get_frame_thumbnail', 'getFrameThumbnail', framePath, size);
  },

  async getFrameUrl(framePath: string): Promise<string> {
    return callApi<string>('get_frame_url', 'getFrameUrl', framePath);
  },

  async getHiddenFrames(projectId: string): Promise<string[]> {
    return callApi<string[]>('get_hidden_frames', 'getHiddenFrames', projectId);
  },

  async setFrameHidden(projectId: string, filename: string, hidden: boolean): Promise<HiddenFramesResponse> {
    return callApi<HiddenFramesResponse>('set_frame_hidden', 'setFrameHidden', projectId, filename, hidden);
  },

  async restoreHiddenFrames(projectId: string): Promise<HiddenFramesResponse> {
    return callApi<HiddenFramesResponse>('restore_hidden_frames', 'restoreHiddenFrames', projectId);
  }
};

/**
 * Process API
 */
export const processApi = {
  async startProcessing(
    projectId: string,
    step: number,
    params: Step1Params | Step2Params | Step3Params
  ): Promise<string> {
    return callApi<string>(
      'start_processing',
      'startProcessing',
      projectId,
      step,
      params as unknown as Record<string, unknown>
    );
  },

  async getTaskStatus(taskId: string): Promise<TaskStatus> {
    return callApi<TaskStatus>('get_task_status', 'getTaskStatus', taskId);
  },

  async resetPostProcessing(projectId: string): Promise<boolean> {
    return callApi<boolean>('reset_post_processing', 'resetPostProcessing', projectId);
  },

  async undoPostProcessing(projectId: string): Promise<boolean> {
    return callApi('undo_post_processing', 'undoPostProcessing', projectId);
  },

  async cancelTask(taskId: string): Promise<boolean> {
    return callApi<boolean>('cancel_task', 'cancelTask', taskId);
  },

  async getStepParams(
    projectId: string,
    step: number
  ): Promise<Step1Params | Step2Params | Step3Params> {
    return callApi<Step1Params | Step2Params | Step3Params>('get_step_params', 'getStepParams', projectId, step);
  },

  async saveStepParams(
    projectId: string,
    step: number,
    params: Partial<Step1Params | Step2Params | Step3Params>
  ): Promise<boolean> {
    return callApi<boolean>(
      'save_step_params',
      'saveStepParams',
      projectId,
      step,
      params as unknown as Record<string, unknown>
    );
  },

  async getBackgroundColor(projectId: string): Promise<BackgroundColor | null> {
    return callApi<BackgroundColor | null>('get_background_color', 'getBackgroundColor', projectId);
  },

  async getGpuRuntimeStatus(): Promise<GpuRuntimeStatus> {
    return callApi<GpuRuntimeStatus>('get_gpu_runtime_status', 'getGpuRuntimeStatus');
  },

  async detectGpuCompatibility(): Promise<GpuCompatibility> {
    return callApi<GpuCompatibility>('detect_gpu_compatibility', 'detectGpuCompatibility');
  },

  async prepareGpuRuntime(model: string, source?: GpuDownloadSource | 'tuna'): Promise<GpuRuntimeStatus> {
    return callApi<GpuRuntimeStatus>('prepare_gpu_runtime', 'prepareGpuRuntime', model, source);
  },

  async cancelGpuRuntimePrepare(): Promise<GpuRuntimeStatus> {
    return callApi<GpuRuntimeStatus>('cancel_gpu_runtime_prepare', 'cancelGpuRuntimePrepare');
  },

  async getModelStatus(model: string = 'u2net'): Promise<ModelStatus> {
    return callApi<ModelStatus>('get_model_status', 'getModelStatus', model);
  },

  async preloadModel(model: string = 'u2net', source?: ModelDownloadSource): Promise<ModelStatus> {
    return callApi<ModelStatus>('preload_model', 'preloadModel', model, source ?? null);
  },

  async retryModel(model: string = 'u2net', source?: ModelDownloadSource): Promise<ModelStatus> {
    return callApi<ModelStatus>('retry_model', 'retryModel', model, source ?? null);
  },

  async cancelModelDownload(model: string = 'u2net'): Promise<ModelStatus> {
    return callApi<ModelStatus>('cancel_model_download', 'cancelModelDownload', model);
  }

}

/**
 * Config API
 */
export const configApi = {
  async getConfig(): Promise<AppConfig> {
    return callApi<AppConfig>('get_config', 'getConfig');
  },

  async saveConfig(config: Partial<AppConfig>): Promise<boolean> {
    return callApi<boolean>('save_config', 'saveConfig', config);
  },

  async setCliGenerationEnabled(enabled: boolean, confirmed: boolean = false): Promise<boolean> {
    const result = await callApi<{ success: boolean }>('save_cli_generation_enabled', 'saveCliGenerationEnabled', enabled, confirmed);
    return result.success;
  },

  async setArkAuditEnabled(enabled: boolean): Promise<boolean> {
    const result = await callApi<{ success: boolean }>('save_ark_audit_enabled', 'saveArkAuditEnabled', enabled);
    return result.success;
  },

  async getAvailableSizes(): Promise<number[]> {
    return callApi<number[]>('get_available_sizes', 'getAvailableSizes');
  }
};

/**
 * System API
 */
export const systemApi = {
  async selectVideoFile(): Promise<string | null> {
    return callApi<string | null>('select_video_file', 'selectVideoFile');
  },

  async selectDirectory(): Promise<string | null> {
    return callApi<string | null>('select_directory', 'selectDirectory');
  },

  async openProjectFolder(projectPath: string): Promise<boolean> {
    return callApi<boolean>('open_project_folder', 'openProjectFolder', projectPath);
  },

  async checkAppUpdate(): Promise<AppUpdateInfo> {
    return callApi<AppUpdateInfo>('check_app_update', 'checkAppUpdate');
  },

  async getGamSkillsStatus(agent: string, checkUpdates = false): Promise<GamSkillsStatus> {
    return callApi<GamSkillsStatus>('get_gam_skills_status', 'getGamSkillsStatus', agent, checkUpdates);
  },

  async installGamSkills(agent: string): Promise<GamSkillsInstallResult> {
    return callApi<GamSkillsInstallResult>('install_gam_skills', 'installGamSkills', agent);
  },

  async getGamSkillsUpdates(): Promise<Record<string, GamSkillsStatus>> {
    return callApi<Record<string, GamSkillsStatus>>('get_gam_skills_updates', 'getGamSkillsUpdates');
  },

  async ignoreAppUpdate(version: string): Promise<boolean> {
    return callApi<boolean>('ignore_app_update', 'ignoreAppUpdate', version);
  },

  async openAppUpdate(): Promise<boolean> {
    return callApi<boolean>('open_app_update', 'openAppUpdate');
  },

  async openGithubRepository(): Promise<boolean> {
    return callApi<boolean>('open_github_repository', 'openGithubRepository');
  },

  async getAppVersion(): Promise<string> {
    return callApi<string>('get_app_version', 'getAppVersion');
  }
};

/**
 * Batch Trim API
 */
export const batchTrimApi = {
  async checkProjects(projectIds: string[]): Promise<ProjectTrimStatus[]> {
    return callApi<ProjectTrimStatus[]>('check_projects_for_trim', 'checkProjectsForTrim', projectIds);
  },

  async references(projectIds: string[]): Promise<TrimReferences> {
    return callApi<TrimReferences>('get_trim_references', 'getTrimReferences', projectIds);
  },

  async previewColor(projectId: string, filename: string, options: TrimCalibration): Promise<TrimPreview> {
    return callApi<TrimPreview>('preview_trim_color', 'previewTrimColor', projectId, filename, options);
  },

  async executeTrim(params: BatchTrimParams): Promise<BatchTrimResult[]> {
    return callApi<BatchTrimResult[]>('execute_batch_trim', 'executeBatchTrim', params);
  }
};

/**
 * Audio API
 */
export const audioApi = {
  async extractSourceAudio(projectId: string): Promise<AudioExtractionResult> {
    return callApi<AudioExtractionResult>('extract_source_audio', 'extractSourceAudio', projectId);
  },

  async loadTimeline(projectId: string): Promise<AudioTimelineResult> {
    return callApi<AudioTimelineResult>('load_timeline', 'loadTimeline', projectId);
  },

  async saveTimeline(projectId: string, timeline: {
    source_fps: number;
    total_frames: number;
    source_wav: string;
    clips: AudioClip[];
  }): Promise<AudioSaveResult> {
    return callApi<AudioSaveResult>('save_timeline', 'saveTimeline', projectId, timeline);
  }
};

/**
 * Seedance video-generation API. The backend returns structured success/error
 * envelopes for every task operation; settings reads are already redacted.
 */
export const seedanceApi = {
  async openVideoDirectory(localId: string): Promise<SeedanceDeleteResult> {
    return callApi('seedance_open_video_directory', 'seedanceOpenVideoDirectory', localId);
  },
  async selectImageFile(): Promise<string | null> {
    return callApi<string | null>('seedance_select_image_file', 'seedanceSelectImageFile');
  },

  async getEditableImage(sourcePath: string): Promise<SeedanceDataResult<{
    image_data_url: string;
    edit_source_data_url: string;
    width: number;
    height: number;
    generation_layout: GenerationLayout | null;
  }>> {
    return callApi('seedance_get_editable_image', 'seedanceGetEditableImage', sourcePath);
  },

  async saveEditedImage(
    sourcePath: string,
    imageDataUrl: string,
    editSourceDataUrl: string,
    generationLayout: GenerationLayout | null
  ): Promise<SeedanceDataResult<{
    path: string;
    width: number;
    height: number;
    generation_layout: GenerationLayout | null;
  }>> {
    return callApi(
      'seedance_save_edited_image',
      'seedanceSaveEditedImage',
      sourcePath,
      imageDataUrl,
      editSourceDataUrl,
      generationLayout
    );
  },

  async saveVideo(localId: string): Promise<SeedanceDataResult<{ saved: boolean; path?: string }>> {
    return callApi<SeedanceDataResult<{ saved: boolean; path?: string }>>(
      'seedance_save_video',
      'seedanceSaveVideo',
      localId
    );
  },

  async createTask(request: SeedanceCreateRequest, source: string = 'api-key'): Promise<SeedanceTaskResult> {
    return callApi<SeedanceTaskResult>('seedance_create_task', 'seedanceCreateTask', request, source);
  },

  async validateRequest(request: SeedanceCreateRequest, source: string = 'api-key'): Promise<SeedanceDataResult<{ valid: true }>> {
    return callApi<SeedanceDataResult<{ valid: true }>>('seedance_validate_request', 'seedanceValidateRequest', request, source);
  },

  async quoteVideo(request: SeedanceCreateRequest): Promise<SeedanceDataResult<{ quote: number }>> {
    return callApi<SeedanceDataResult<{ quote: number }>>('seedance_quote_video', 'seedanceQuoteVideo', request);
  },

  async listTasks(): Promise<SeedanceTaskListResult> {
    return callApi<SeedanceTaskListResult>('seedance_list_tasks', 'seedanceListTasks');
  },

  async getTask(localId: string): Promise<SeedanceTaskResult> {
    return callApi<SeedanceTaskResult>('seedance_get_task', 'seedanceGetTask', localId);
  },

  async getRegenerationDraft(localId: string): Promise<SeedanceDataResult<SeedanceRegenerationDraft>> {
    return callApi<SeedanceDataResult<SeedanceRegenerationDraft>>(
      'seedance_get_regeneration_draft',
      'seedanceGetRegenerationDraft',
      localId
    );
  },

  async getContinuationDraft(localId: string): Promise<SeedanceDataResult<SeedanceRegenerationDraft>> {
    return callApi<SeedanceDataResult<SeedanceRegenerationDraft>>(
      'seedance_get_continuation_draft',
      'seedanceGetContinuationDraft',
      localId
    );
  },

  async cancelTask(localId: string): Promise<SeedanceTaskResult> {
    return callApi<SeedanceTaskResult>('seedance_cancel_task', 'seedanceCancelTask', localId);
  },

  async retryTask(localId: string): Promise<SeedanceTaskResult> {
    return callApi<SeedanceTaskResult>('seedance_retry_task', 'seedanceRetryTask', localId);
  },

  async retryDownload(localId: string): Promise<SeedanceTaskResult> {
    return callApi<SeedanceTaskResult>('seedance_retry_download', 'seedanceRetryDownload', localId);
  },

  async continueTask(localId: string): Promise<SeedanceTaskResult> {
    return callApi<SeedanceTaskResult>('seedance_continue_task', 'seedanceContinueTask', localId);
  },

  async deleteTask(localId: string, allowProtected: boolean = false): Promise<SeedanceDeleteResult> {
    return callApi<SeedanceDeleteResult>('seedance_delete_task', 'seedanceDeleteTask', localId, allowProtected);
  },

  async handoff(localId: string, role: string, action: string): Promise<SeedanceHandoffResult> {
    return callApi<SeedanceHandoffResult>('seedance_handoff', 'seedanceHandoff', localId, role, action);
  },

  async getSettings(): Promise<SeedanceSettings> {
    return callApi<SeedanceSettings>('seedance_get_settings', 'seedanceGetSettings');
  },

  async saveSettings(settings: SeedanceSettingsUpdate): Promise<SeedanceSettingsResult> {
    return callApi<SeedanceSettingsResult>('seedance_save_settings', 'seedanceSaveSettings', settings);
  },

  async testConnection(apiKey?: string, provider?: ApiKeyProvider): Promise<SeedanceDataResult<{ configured: true }>> {
    const args = provider === undefined ? [apiKey] : [apiKey, provider];
    return callApi('seedance_test_connection', 'seedanceTestConnection', ...args);
  },

  async getCacheStatus(): Promise<SeedanceDataResult<SeedanceCacheInfo>> {
    return callApi<SeedanceDataResult<SeedanceCacheInfo>>('seedance_cache_status', 'seedanceCacheStatus');
  },

  async cleanCache(olderThanDays?: number): Promise<SeedanceDataResult<SeedanceCacheCleanResult>> {
    return callApi<SeedanceDataResult<SeedanceCacheCleanResult>>(
      'seedance_clean_cache',
      'seedanceCleanCache',
      olderThanDays
    );
  }
};

/**
 * Seedream image-generation API. Reuses the same Ark API key as Seedance.
 */
export const seedreamApi = {
  async openImageDirectory(localId: string, attemptIndex: number): Promise<SeedreamDeleteResult> {
    return callApi('seedream_open_image_directory', 'seedreamOpenImageDirectory', localId, attemptIndex);
  },

  async importReferenceImage(imageDataUrl: string, filename: string): Promise<
    { success: true; path: string } | { success: false; error: { code: string; message: string } }
  > {
    return callApi('seedream_import_reference_image', 'seedreamImportReferenceImage', imageDataUrl, filename);
  },
  async selectImageFile(): Promise<string | null> {
    return callApi<string | null>('seedream_select_image_file', 'seedreamSelectImageFile');
  },

  async createBatch(request: SeedreamCreateRequest, source: string = 'api-key'): Promise<SeedreamBatchResult> {
    return callApi<SeedreamBatchResult>('seedream_create_batch', 'seedreamCreateBatch', request, source);
  },

  /** 步骤 2 AI 拆层抠图：单帧拆为底图 + 前景层，max_images/size 由服务端强制。 */
  async splitLayers(request: LayerSplitRequest): Promise<LayerSplitResult> {
    return callApi<LayerSplitResult>('seedream_split_layers', 'seedreamSplitLayers', request);
  },

  async beginLayerBatch(request: {
    project_path: string;
    frame_paths: string[];
    prompt: string;
    base_result_id?: string;
  }): Promise<SeedreamDataResult<LayerBatchRecord>> {
    return callApi('seedream_begin_layer_batch', 'seedreamBeginLayerBatch', request);
  },

  async processLayerFrame(request: {
    project_path: string;
    batch_id: string;
    image_path: string;
    resume?: boolean;
    local_only?: boolean;
    box_only?: boolean;
    source?: string;
    model?: string;
    size?: string;
  }): Promise<LayerSplitResult> {
    const result = await callApi<SeedreamDataResult<{
      summary: LayerSplitSummary;
      billing: LayerSplitBilling;
    }>>('seedream_process_layer_frame', 'seedreamProcessLayerFrame', request);
    return result.success
      ? { success: true, summary: result.data.summary, billing: result.data.billing }
      : result;
  },

  async layerSplitCapabilities(): Promise<SeedreamDataResult<PlatformLayerSplitCapabilitiesData>> {
    return callApi<SeedreamDataResult<PlatformLayerSplitCapabilitiesData>>(
      'seedream_layer_split_capabilities',
      'seedreamLayerSplitCapabilities',
    );
  },

  async quoteLayerSplit(request: { model: string; size: string }): Promise<SeedreamDataResult<PlatformLayerSplitQuoteData>> {
    return callApi<SeedreamDataResult<PlatformLayerSplitQuoteData>>(
      'seedream_quote_layer_split',
      'seedreamQuoteLayerSplit',
      request,
    );
  },

  async publishLayerBatch(request: { project_path: string; batch_id: string }): Promise<SeedreamDataResult<LayerResultRecord>> {
    return callApi('seedream_publish_layer_batch', 'seedreamPublishLayerBatch', request);
  },

  async listLayerResults(projectPath: string): Promise<SeedreamDataResult<{
    results: LayerResultRecord[];
    local_result?: ComparisonResult | null;
    pending_batches?: PendingLayerBatch[];
  }>> {
    return callApi('seedream_list_layer_results', 'seedreamListLayerResults', { project_path: projectPath });
  },

  async renameLayerResult(projectPath: string, resultId: string, name: string): Promise<SeedreamDataResult<{ name: string }>> {
    return callApi('seedream_rename_layer_result', 'seedreamRenameLayerResult', {
      project_path: projectPath, result_id: resultId, name,
    });
  },

  async layerCalibration(projectPath: string, resultId: string): Promise<SeedreamDataResult<Record<string, string>>> {
    return callApi('seedream_layer_calibration', 'seedreamLayerCalibration', {
      project_path: projectPath, result_id: resultId,
    });
  },

  async selectLayerResult(projectPath: string, resultId: string): Promise<SeedreamDataResult<LayerResultRecord>> {
    return callApi('seedream_select_layer_result', 'seedreamSelectLayerResult', {
      project_path: projectPath,
      result_id: resultId,
    });
  },

  async restoreLayerResult(projectPath: string, resultId: string): Promise<SeedreamDataResult<LayerResultRecord>> {
    return callApi('seedream_restore_layer_result', 'seedreamRestoreLayerResult', {
      project_path: projectPath,
      result_id: resultId,
    });
  },

  /** 平台源单价报价（只依赖 model + resolution）；总数 = 单价 × count。 */
  async quoteImage(request: SeedreamCreateRequest): Promise<SeedreamDataResult<{ quote: number }>> {
    return callApi<SeedreamDataResult<{ quote: number }>>('seedream_quote_image', 'seedreamQuoteImage', request);
  },

  async getBatch(localId: string): Promise<SeedreamBatchResult> {
    return callApi<SeedreamBatchResult>('seedream_get_batch', 'seedreamGetBatch', localId);
  },

  async listBatches(): Promise<SeedreamBatchListResult> {
    return callApi<SeedreamBatchListResult>('seedream_list_batches', 'seedreamListBatches');
  },

  async saveImage(localId: string, attemptIndex: number): Promise<SeedreamDataResult<{ saved: boolean; path?: string }>> {
    return callApi<SeedreamDataResult<{ saved: boolean; path?: string }>>(
      'seedream_save_image',
      'seedreamSaveImage',
      localId,
      attemptIndex
    );
  },

  async resizeCharacter(
    localId: string,
    attemptIndex: number,
    top: number,
    bottom: number,
    targetHeight: number,
    bottomDistance: number
  ): Promise<SeedreamDataResult<SeedreamCharacterResizeResult>> {
    return callApi<SeedreamDataResult<SeedreamCharacterResizeResult>>(
      'seedream_resize_character',
      'seedreamResizeCharacter',
      localId,
      attemptIndex,
      top,
      bottom,
      targetHeight,
      bottomDistance
    );
  },

  async restoreCharacter(
    localId: string,
    attemptIndex: number
  ): Promise<SeedreamDataResult<SeedreamCharacterRestoreResult>> {
    return callApi<SeedreamDataResult<SeedreamCharacterRestoreResult>>(
      'seedream_restore_character',
      'seedreamRestoreCharacter',
      localId,
      attemptIndex
    );
  },

  async applyEraser(
    localId: string,
    attemptIndex: number,
    imageDataUrl: string,
    editSourceDataUrl: string,
    generationLayout: GenerationLayout | null
  ): Promise<SeedreamDataResult<SeedreamEraserResult>> {
    return callApi<SeedreamDataResult<SeedreamEraserResult>>(
      'seedream_apply_eraser',
      'seedreamApplyEraser',
      localId,
      attemptIndex,
      imageDataUrl,
      editSourceDataUrl,
      generationLayout
    );
  },

  async getHandoffImage(localId: string, attemptIndex: number): Promise<SeedreamDataResult<SeedreamHandoffImage>> {
    return callApi<SeedreamDataResult<SeedreamHandoffImage>>(
      'seedream_get_handoff_image',
      'seedreamGetHandoffImage',
      localId,
      attemptIndex
    );
  },

  async deleteBatch(localId: string): Promise<SeedreamDeleteResult> {
    return callApi<SeedreamDeleteResult>('seedream_delete_batch', 'seedreamDeleteBatch', localId);
  },

  async getRegenerationDraft(localId: string): Promise<SeedreamDataResult<SeedreamRegenerationDraft>> {
    return callApi<SeedreamDataResult<SeedreamRegenerationDraft>>(
      'seedream_get_regeneration_draft',
      'seedreamGetRegenerationDraft',
      localId
    );
  },

  async retryDownload(localId: string, attemptIndex: number): Promise<SeedreamBatchResult> {
    return callApi<SeedreamBatchResult>('seedream_retry_download', 'seedreamRetryDownload', localId, attemptIndex);
  },

  async getSettings(): Promise<SeedreamSettingsResult> {
    return callApi<SeedreamSettingsResult>('seedream_get_settings', 'seedreamGetSettings');
  },

  async saveSettings(settings: SeedreamSettings): Promise<SeedreamSettingsResult> {
    return callApi<SeedreamSettingsResult>('seedream_save_settings', 'seedreamSaveSettings', settings);
  },

  async getActiveAttemptCount(): Promise<SeedreamActiveCountResult> {
    return callApi<SeedreamActiveCountResult>(
      'seedream_get_active_attempt_count',
      'seedreamGetActiveAttemptCount'
    );
  },

  async confirmExit(): Promise<SeedreamExitConfirmResult> {
    return callApi<SeedreamExitConfirmResult>('seedream_confirm_exit', 'seedreamConfirmExit');
  }
};

/**
 * Storage settings & migration API
 */
export const storageApi = {
  async getSettings(): Promise<StorageSettingsResult> {
    return callApi<StorageSettingsResult>('storage_get_settings', 'storageGetSettings');
  },

  async saveSettings(draft: StorageSettingsDraft): Promise<StorageSaveResult> {
    return callApi<StorageSaveResult>('storage_save_settings', 'storageSaveSettings', draft);
  },

  async executeMigration(token: string): Promise<StorageMigrationResult> {
    return callApi<StorageMigrationResult>('storage_execute_migration', 'storageExecuteMigration', token);
  },

  async getMigrationState(): Promise<StorageMigrationStateResult> {
    return callApi<StorageMigrationStateResult>('storage_migration_state', 'storageMigrationState');
  }
};

/**
 * App lifecycle API
 */
export const lifecycleApi = {
  async requestAppRestart(): Promise<{ success: boolean; restart_requested?: boolean; error?: string }> {
    return callApi<{ success: boolean; restart_requested?: boolean; error?: string }>(
      'request_app_restart',
      'requestAppRestart'
    );
  },
  async closeApp(): Promise<{ success: boolean; close_requested?: boolean; error?: string }> {
    return callApi<{ success: boolean; close_requested?: boolean; error?: string }>(
      'close_app',
      'closeApp'
    );
  }
};

/**
 * Platform (ForFuner AI) bridge config. The platform base URL + JWT live in
 * Python process memory only; the frontend re-pushes them whenever auth state
 * changes (see stores/auth.ts token watcher).
 */
export const platformApi = {
  async setConfig(baseUrl: string, token: string | null, owner?: string): Promise<{ success: boolean; error?: string }> {
    return callApi<{ success: boolean; error?: string }>('set_platform_config', 'setPlatformConfig', baseUrl, token, ...(owner === undefined ? [] : [owner]));
  },

  /** 平台可售能力清单；平台源下渲染模型/参数选项的唯一来源。 */
  async getCapabilities(): Promise<PlatformDataResult<PlatformCapabilities>> {
    return callApi<PlatformDataResult<PlatformCapabilities>>(
      'get_platform_capabilities',
      'getPlatformCapabilities',
    );
  }
};

/**
 * Combined API export
 */
export const api = {
  project: projectApi,
  video: videoApi,
  frame: frameApi,
  process: processApi,
  config: configApi,
  system: systemApi,
  batchTrim: batchTrimApi,
  audio: audioApi,
  seedance: seedanceApi,
  seedream: seedreamApi,
  storage: storageApi,
  sourceMedia: {
    list: () => callApi<SourceMedia[]>('source_media_list', 'sourceMediaList'),
    get: (id: string) => callApi<SourceMedia | null>('source_media_get', 'sourceMediaGet', id),
    import: () => callApi<{ items: SourceMedia[]; failed: string[] }>('source_media_import', 'sourceMediaImport'),
    openDirectory: (id: string) => callApi<boolean>('source_media_open_directory', 'sourceMediaOpenDirectory', id),
    imageInput: (id: string) => callApi<string>('source_media_image_input', 'sourceMediaImageInput', id),
    editImage: (id: string, image: string, source: string, layout: GenerationLayout | null) =>
      callApi<SourceMedia>('source_media_edit_image', 'sourceMediaEditImage', id, image, source, layout),
    restoreImage: (id: string) => callApi<SourceMedia>('source_media_restore_image', 'sourceMediaRestoreImage', id),
    delete: (id: string) => callApi<boolean>('source_media_delete', 'sourceMediaDelete', id),
    createProject: (id: string, role: string, action: string) =>
      callApi<Project>('source_media_create_project', 'sourceMediaCreateProject', id, role, action),
  },
  lifecycle: lifecycleApi,
  platform: platformApi,
  isAvailable: isApiAvailable
};
