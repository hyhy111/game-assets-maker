import { onMounted } from 'vue';
import { useI18n } from 'vue-i18n';
import { useAICreationStore } from '@/stores/aiCreation';
import { useAuthStore } from '@/stores/auth';
import { BYTEPLUS_MODELS, VOLCENGINE_VIDEO_IDS } from '@/custom-key-models';
import type { PlatformCapabilities, SeedanceTaskRequest, SeedreamAttemptRequest } from '@/types';

type MediaKind = 'video' | 'image';

// Include exact model IDs saved by older clients so task history has labels offline.
const LOCAL_LABEL_KEYS: Record<MediaKind, Record<string, string>> = {
  video: {
    standard: 'seedance.models.standard',
    fast: 'seedance.models.fast',
    mini: 'seedance.models.mini',
    [VOLCENGINE_VIDEO_IDS.standard]: 'seedance.models.standard',
    [VOLCENGINE_VIDEO_IDS.fast]: 'seedance.models.fast',
    [VOLCENGINE_VIDEO_IDS.mini]: 'seedance.models.mini',
  },
  image: {
    'seedream-5.5': 'seedream.models.seedream55',
    pro: 'seedream.models.pro',
    flash: 'seedream.models.flash',
    lite: 'seedream.models.lite',
    'doubao-seedream-5-0-pro-260628': 'seedream.models.pro',
    'doubao-seedream-5-0-flash-260915': 'seedream.models.flash',
    'doubao-seedream-5-0-260128': 'seedream.models.lite',
    'doubao-seedream-5-5-261028': 'seedream.models.seedream55',
  },
};

function serverDisplayName(capabilities: PlatformCapabilities | null, model: string): string | null {
  if (!capabilities) return null;
  const entries = [...(capabilities.video?.models ?? []), ...(capabilities.image?.models ?? [])];
  const hit = entries.find((entry) => entry.model === model);
  const name = hit?.displayName?.trim();
  return name ? name : null;
}

/** Prefer the current platform name, then a local label, then the saved ID. */
export function useModelDisplayName() {
  const workspace = useAICreationStore();
  const auth = useAuthStore();
  const { t } = useI18n();

  // 详情页/任务列表也要能显示服务端名字，所以这一层自己把能力清单拉起来
  // （store 内部按 in-flight 去重，重复调用不会多发请求）。
  onMounted(() => {
    if (auth.isLoggedIn) void workspace.ensureCapabilities();
  });

  function modelName(value: string | SeedanceTaskRequest | SeedreamAttemptRequest | null | undefined, kind?: MediaKind): string {
    // The provider used for a saved generation can differ from the current key.
    const model = typeof value === 'string' ? value : value?.model_id || value?.model;
    if (!model) return '';
    const fromServer = serverDisplayName(workspace.capabilities, model);
    if (fromServer) return fromServer;
    const bytePlus = Object.values(BYTEPLUS_MODELS).find(entry => entry.id === model);
    if (bytePlus) return bytePlus.label;

    const key = kind ? LOCAL_LABEL_KEYS[kind][model] : (LOCAL_LABEL_KEYS.video[model] ?? LOCAL_LABEL_KEYS.image[model]);
    if (key) {
      const text = t(key);
      // t() 在词条缺失时返回 key 本身——那种情况下退回模型标识，别把 key 当文案渲染
      if (text && text !== key) return text;
    }
    return model;
  }

  return { modelName };
}
