import type {
  SeedreamBatch,
  SeedreamBatchStatus,
  SeedreamCreateRequest,
  SeedreamModel,
  SeedreamModelRef,
  SeedreamRatio,
  SeedreamResolution,
  PlatformModelCapability,
} from '@/types';
export const SEEDREAM_55 = 'seedream-5.5';
export const SEEDREAM_55_ENABLED = import.meta.env?.DEV === true;

export const MODEL_RESOLUTIONS: Record<SeedreamModel, SeedreamResolution[]> = {
  [SEEDREAM_55]: ['1K', '1.5K', '2K'],
  pro: ['1K', '1.5K', '2K'],
  flash: ['1K', '1.5K', '2K'],
};

export const ALLOWED_RATIOS: SeedreamRatio[] = ['1:1', '16:9', '9:16', '4:3', '3:4'];

// Retain retired model names for historical batches only.
export const MODEL_LABELS: Record<string, string> = {
  [SEEDREAM_55]: 'Seedream 5.5',
  pro: 'Seedream 5.0 Pro',
  flash: 'Seedream 5.0 Flash',
  lite: 'Seedream 5.0 Lite',
};

export const ALLOWED_COUNTS = [1, 2, 3, 4] as const;
export const DEFAULT_COUNT = 1;

export interface CreateForm {
  prompt: string;
  /** 直连模式是本地短键；平台源是能力清单下发的上游 ID */
  model: SeedreamModelRef;
  resolution: SeedreamResolution;
  ratio: SeedreamRatio;
  count: number;
  reference_image: string;
  transparent_background: boolean;
}

export function defaultForm(defaultCount: number = DEFAULT_COUNT): CreateForm {
  return {
    prompt: '', model: 'pro', resolution: '2K', ratio: '16:9', count: defaultCount,
    reference_image: '', transparent_background: false,
  };
}

/** 本地预设表只覆盖直连短键；平台源下返回空数组表示"本地不管"。 */
export function localModelResolutions(model: string): SeedreamResolution[] {
  return MODEL_RESOLUTIONS[model as SeedreamModel] ?? [];
}

export function correctResolution(model: SeedreamModelRef, resolution: SeedreamResolution): SeedreamResolution {
  const allowed = localModelResolutions(model);
  if (!allowed.length) return resolution;
  return allowed.includes(resolution) ? resolution : allowed[0];
}

export function correctPlatformImageParameters(
  model: SeedreamModelRef,
  resolution: SeedreamResolution,
  models: readonly PlatformModelCapability[],
  preferredModel = '',
): Pick<CreateForm, 'model' | 'resolution'> {
  const entry = models.find(candidate => candidate.model === model)
    ?? models.find(candidate => candidate.model === preferredModel)
    ?? models[0];
  if (!entry) return { model, resolution };
  const sizes = (entry.sizes ?? []) as SeedreamResolution[];
  return {
    model: entry.model,
    resolution: sizes.length && !sizes.includes(resolution) ? sizes[0] : resolution,
  };
}

/** 模型展示名：认识的用本地文案，不认识的（运营新上的）直接显示上游 ID。 */
export function modelLabel(model: string): string {
  return MODEL_LABELS[model as SeedreamModel] ?? model;
}

/** 是否为 Seedream 5.5 模型（直连本地短键或平台下发的上游 ID）。 */
export function isSeedream55Model(model: string): boolean {
  return model === SEEDREAM_55 || model.startsWith('doubao-seedream-5-5-');
}

export function createRequest(form: CreateForm): SeedreamCreateRequest {
  return {
    prompt: form.prompt.trim(),
    model: form.model,
    resolution: form.resolution,
    ratio: form.ratio,
    count: form.count,
    reference_image: form.reference_image || null,
    ...(isSeedream55Model(form.model) && form.transparent_background ? { transparent_background: true } : {}),
  };
}

const CJK_REGEX = /[㐀-鿿\u{20000}-\u{2ebef}]/u;

export function promptCount(prompt: string) {
  const trimmed = prompt.trim();
  const chinese = CJK_REGEX.test(trimmed);
  return {
    chinese,
    count: chinese ? [...trimmed].length : (trimmed.match(/\S+/g) ?? []).length,
    limit: chinese ? 300 : 600,
  };
}

export function isPromptOverLimit(prompt: string): boolean {
  const info = promptCount(prompt);
  return info.count > info.limit;
}

const ACTIVE_ATTEMPT_STATUSES = new Set(['queued', 'generating', 'downloading']);

export function batchStatus(batch: SeedreamBatch): SeedreamBatchStatus {
  if (batch.status) return batch.status;
  // Fallback aggregation for backwards compatibility.
  const attempts = batch.attempts;
  if (!attempts.length) return 'generating';
  const statuses = attempts.map((a) => a.status);
  if (statuses.some((s) => ACTIVE_ATTEMPT_STATUSES.has(s))) return 'generating';
  if (statuses.every((s) => s === 'succeeded')) return 'completed';
  const hasSuccess = statuses.some((s) => s === 'succeeded');
  if (hasSuccess) return 'partially_complete';
  const hasUnknown = statuses.some((s) => s === 'unknown');
  return hasUnknown ? 'unknown' : 'failed';
}

export function isBatchActive(batch: SeedreamBatch): boolean {
  return batchStatus(batch) === 'generating';
}

export function isBatchDeletable(batch: SeedreamBatch): boolean {
  return !isBatchActive(batch);
}

export function formatElapsed(seconds: number): string {
  const total = Math.max(0, Math.floor(seconds || 0));
  const minutes = Math.floor(total / 60);
  const secondsPart = total % 60;
  const part = (value: number) => String(value).padStart(2, '0');
  return minutes >= 60
    ? `${part(Math.floor(minutes / 60))}:${part(minutes % 60)}:${part(secondsPart)}`
    : `${part(minutes)}:${part(secondsPart)}`;
}

const CIRCLED_NUMBERS = '①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳';

/**
 * Compute a stable circle sequence number for batches with identical submit
 * generation parameters. Batches with different
 * parameters do not participate in the same sequence. The backend also
 * provides this in `list_batches`; this helper is a frontend fallback for
 * real-time event updates that don't carry the sequence field.
 */
export function batchSignature(batch: SeedreamBatch): string {
  const r = batch.request;
  return JSON.stringify([r.prompt, r.model, r.resolution, r.ratio, r.count, r.transparent_background ?? false]);
}

export function duplicateBatchSequence(batch: SeedreamBatch, batches: SeedreamBatch[]): string {
  // Prefer the backend-provided sequence when available.
  if (batch.sequence) return batch.sequence;
  const signature = batchSignature(batch);
  const duplicates = batches
    .filter((candidate) => batchSignature(candidate) === signature)
    .sort((left, right) => (
      left.created_at === right.created_at
        ? left.local_id.localeCompare(right.local_id)
        : left.created_at.localeCompare(right.created_at)
    ));
  if (duplicates.length < 2) return '';
  const sequence = duplicates.findIndex((candidate) => candidate.local_id === batch.local_id) + 1;
  return sequence >= 1 && sequence <= CIRCLED_NUMBERS.length
    ? CIRCLED_NUMBERS[sequence - 1]
    : `(${sequence})`;
}
