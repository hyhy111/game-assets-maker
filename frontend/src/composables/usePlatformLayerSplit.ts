import { computed, reactive } from 'vue';

/** 与后端 seedream.manager.PLATFORM_SOURCE 一致。 */
export const PLATFORM_LAYER_SPLIT_SOURCE = 'forfuner-ai';
export const PLATFORM_SPLIT_BILLING_NOTICE = '按所选模型与尺寸档报价计费，失败自动全额退还';
export const PLATFORM_SPLIT_UNAVAILABLE_TEXT = '平台拆层暂未开放';

export interface PlatformLayerSplitModel {
  model: string;
  displayName?: string;
  sizes?: string[];
}

export interface PlatformLayerSplitCapabilitiesData {
  models?: PlatformLayerSplitModel[];
  maxImages?: number;
}

export interface PlatformLayerSplitQuoteData {
  quote?: number;
  baseCredits?: number;
  canSubmit?: boolean;
  shortfall?: number;
  message?: string;
  generalAvailable?: number;
  bonusAvailable?: number;
}

type Envelope<T> = { success: true; data: T } | { success: false; error?: { code?: string; message?: string } };
type MaybeEnvelope<T> = Envelope<T> | T;

export interface PlatformLayerSplitDeps {
  fetchCapabilities: () => Promise<MaybeEnvelope<PlatformLayerSplitCapabilitiesData>>;
  quoteSplit: (body: { model: string; size: string }) => Promise<MaybeEnvelope<PlatformLayerSplitQuoteData>>;
}

export interface LayerSplitFrameBase {
  project_path: string;
  batch_id: string;
  image_path: string;
}

export function sizeLabelText(size: string): string {
  return size.toLowerCase() === 'auto' ? 'auto（自动）' : size;
}

/**
 * 构造传给 process_layer_frame 的请求体：
 * 自定义 Key（platform 为 null）逐字段保持原样；平台源附带 source/model/size。
 */
export function buildLayerSplitFramePayload<T extends LayerSplitFrameBase>(
  base: T,
  platform: { source: string; model: string; size: string } | null,
): T & Partial<{ source: string; model: string; size: string }> {
  return (platform ? { ...base, ...platform } : { ...base }) as T & Partial<{
    source: string;
    model: string;
    size: string;
  }>;
}

function isFailure<T>(value: MaybeEnvelope<T>): value is { success: false; error?: { code?: string; message?: string } } {
  return typeof value === 'object' && value !== null && (value as { success?: unknown }).success === false;
}

function unwrap<T>(value: MaybeEnvelope<T>): T {
  if (typeof value === 'object' && value !== null && 'data' in value && 'success' in value) {
    return (value as { data: T }).data;
  }
  return value as T;
}

/**
 * 步骤 2 平台源拆层状态：模型/尺寸只来自服务端 capabilities，单帧价格来自 quote-preview。
 * 不回退自定义 Key，不使用 90 积分硬编码；用 reactive 包裹返回值使模板与脚本访问一致。
 */
export function usePlatformLayerSplit(deps: PlatformLayerSplitDeps, options: { debounceMs?: number } = {}) {
  const debounceMs = options.debounceMs ?? 300;
  const state = reactive({
    loading: false,
    loaded: false,
    models: [] as PlatformLayerSplitModel[],
    maxImages: 2,
    selectedModel: '',
    size: '',
    quote: null as number | null,
    canSubmit: false,
    shortfall: 0,
    message: '',
    error: '',
    errorCode: '',
    generalAvailable: null as number | null,
    bonusAvailable: null as number | null,
  });
  let timer: ReturnType<typeof setTimeout> | null = null;
  let seq = 0;
  let capabilityRequest = 0;

  function currentModelEntry(): PlatformLayerSplitModel | undefined {
    return state.models.find((m) => m.model === state.selectedModel);
  }

  function sizesForCurrentModel(): string[] {
    return currentModelEntry()?.sizes ?? [];
  }

  function convergeSize() {
    const sizes = sizesForCurrentModel();
    if (!sizes.includes(state.size)) {
      state.size = sizes[0] ?? '';
    }
  }

  function scheduleQuote() {
    if (timer) clearTimeout(timer);
    state.quote = null;
    state.canSubmit = false;
    state.message = '';
    state.shortfall = 0;
    const token = ++seq;
    if (!state.selectedModel || !state.size) return;
    timer = setTimeout(() => {
      void runQuote(token);
    }, debounceMs);
  }

  async function runQuote(token: number) {
    const body = { model: state.selectedModel, size: state.size };
    try {
      const raw = await deps.quoteSplit(body);
      if (token !== seq) return;
      if (isFailure(raw)) {
        state.canSubmit = false;
        state.quote = null;
        state.message = '';
        state.error = raw.error?.message || '报价失败';
        state.errorCode = raw.error?.code || '';
        return;
      }
      const data = unwrap(raw);
      state.quote = typeof data.quote === 'number' ? data.quote : null;
      state.canSubmit = data.canSubmit === true && (state.quote ?? 0) > 0;
      state.shortfall = typeof data.shortfall === 'number' ? data.shortfall : 0;
      state.message = data.message || '';
      state.generalAvailable = typeof data.generalAvailable === 'number' ? data.generalAvailable : null;
      state.bonusAvailable = typeof data.bonusAvailable === 'number' ? data.bonusAvailable : null;
      state.error = '';
      state.errorCode = '';
    } catch (err) {
      if (token !== seq) return;
      state.canSubmit = false;
      state.quote = null;
      state.message = '';
      state.error = err instanceof Error ? err.message : String(err);
      state.errorCode = '';
    }
  }

  async function refreshCapabilities() {
    const current = ++capabilityRequest;
    seq += 1;
    if (timer) clearTimeout(timer);
    state.quote = null;
    state.canSubmit = false;
    state.loading = true;
    state.error = '';
    state.errorCode = '';
    try {
      const raw = await deps.fetchCapabilities();
      if (current !== capabilityRequest) return;
      if (isFailure(raw)) {
        state.models = [];
        state.selectedModel = '';
        state.size = '';
        state.quote = null;
        state.canSubmit = false;
        state.message = '';
        state.generalAvailable = null;
        state.bonusAvailable = null;
        state.error = raw.error?.message || PLATFORM_SPLIT_UNAVAILABLE_TEXT;
        state.errorCode = raw.error?.code || '';
        state.loaded = true;
        return;
      }
      const data = unwrap(raw);
      const list = Array.isArray(data.models) ? data.models : [];
      state.models = list
        .filter((m) => m && typeof m.model === 'string' && m.model.length > 0)
        .map((m) => ({ ...m, sizes: Array.isArray(m.sizes) ? m.sizes.filter((s) => !!s) : [] }))
        .filter((m) => m.sizes.length > 0);
      if (typeof data.maxImages === 'number') state.maxImages = data.maxImages;
      if (!state.models.some((m) => m.model === state.selectedModel)) {
        state.selectedModel = state.models[0]?.model ?? '';
      }
      convergeSize();
      state.loaded = true;
      scheduleQuote();
    } catch (err) {
      if (current !== capabilityRequest) return;
      state.models = [];
      state.selectedModel = '';
      state.size = '';
      state.quote = null;
      state.canSubmit = false;
      state.message = '';
      state.error = err instanceof Error ? err.message : String(err);
      state.errorCode = '';
      state.loaded = true;
    } finally {
      if (current === capabilityRequest) state.loading = false;
    }
  }

  function setModel(model: string) {
    if (state.selectedModel === model) return;
    state.selectedModel = model;
    convergeSize();
    scheduleQuote();
  }

  function setSize(size: string) {
    const sizes = sizesForCurrentModel();
    state.size = sizes.includes(size) ? size : (sizes[0] ?? '');
    scheduleQuote();
  }

  /** 切回自定义 Key 时取消未触发的报价定时器并使在途报价失效，清空平台报价缓存。 */
  function reset() {
    capabilityRequest += 1;
    if (timer) clearTimeout(timer);
    timer = null;
    seq += 1;
    state.models = [];
    state.selectedModel = '';
    state.size = '';
    state.quote = null;
    state.canSubmit = false;
    state.shortfall = 0;
    state.message = '';
    state.error = '';
    state.errorCode = '';
    state.generalAvailable = null;
    state.bonusAvailable = null;
    state.loaded = false;
    state.loading = false;
  }

  return reactive({
    state,
    models: computed(() => state.models),
    selectedModel: computed(() => state.selectedModel),
    size: computed(() => state.size),
    quote: computed(() => state.quote),
    canSubmit: computed(() => state.canSubmit),
    errorCode: computed(() => state.errorCode),
    unauthorized: computed(() => state.errorCode === 'UNAUTHORIZED' || state.errorCode === 'PLATFORM_NOT_CONFIGURED'),
    unavailable: computed(() => state.loaded && state.models.length === 0),
    canStart: computed(
      () =>
        state.models.length > 0
        && !!state.selectedModel
        && !!state.size
        && state.quote !== null
        && state.quote > 0
        && state.canSubmit,
    ),
    billingNotice: PLATFORM_SPLIT_BILLING_NOTICE,
    unavailableText: PLATFORM_SPLIT_UNAVAILABLE_TEXT,
    sizesForCurrentModel,
    refreshCapabilities,
    setModel,
    setSize,
    reset,
    frameRequestExtra: (): { source: string; model: string; size: string } | null => {
      if (!state.selectedModel || !state.size) return null;
      return { source: PLATFORM_LAYER_SPLIT_SOURCE, model: state.selectedModel, size: state.size };
    },
  });
}
