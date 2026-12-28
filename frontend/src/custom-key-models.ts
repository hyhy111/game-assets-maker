import type { ModelOption } from '@/platform-models';
import type { ApiKeyProvider, SeedanceModel } from '@/types';

export const VOLCENGINE_VIDEO_IDS: Record<SeedanceModel, string> = {
  standard: 'doubao-seedance-2-0-260128',
  fast: 'doubao-seedance-2-0-fast-260128',
  mini: 'doubao-seedance-2-0-mini-260615',
};

// Creation uses local short keys. History can also contain the provider's full ID.
export const BYTEPLUS_MODELS: Record<string, { id: string; label: string }> = {
  standard: { id: 'dreamina-seedance-2-0-260128', label: 'Dreamina Seedance 2.0' },
  fast: { id: 'dreamina-seedance-2-0-fast-260128', label: 'Dreamina Seedance 2.0 Fast' },
  mini: { id: 'dreamina-seedance-2-0-mini-260615', label: 'Dreamina Seedance 2.0 Mini' },
  'seedream-5.5': { id: 'dola-seedream-5-5-261028', label: 'Dola Seedream 5.5' },
  pro: { id: 'dola-seedream-5-0-pro-260628', label: 'Dola Seedream 5.0 Pro' },
  flash: { id: 'dola-seedream-5-0-flash-260915', label: 'Dola Seedream 5.0 Flash' },
};

// Only known versions are equivalent. Future platform IDs must match exactly.
export const VIDEO_MODEL_ALIASES = Object.entries(VOLCENGINE_VIDEO_IDS).map(
  ([key, id]) => [key, id, BYTEPLUS_MODELS[key].id],
);

export function customKeyModelOptions(provider: ApiKeyProvider | undefined, options: ModelOption[]): ModelOption[] {
  if (provider !== 'byteplus') return options;
  return options.map(option => ({ ...option, label: BYTEPLUS_MODELS[option.value]?.label ?? option.label }));
}
