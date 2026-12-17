<template>
  <div class="space-y-2 text-xs">
    <form
      class="flex gap-2"
      @submit.prevent="save"
    >
      <input
        v-model="draft"
        class="min-w-0 flex-1 rounded-lg border border-dark-border bg-dark-surface px-2 text-gray-100"
        :placeholder="t('step2.aiSplit.versionName')"
        :aria-label="t('step2.aiSplit.versionName')"
        maxlength="60"
      >
      <Button
        type="submit"
        size="sm"
        variant="secondary"
        :disabled="saving || draft.trim() === (current.name ?? '')"
      >
        {{ t('step2.aiSplit.saveName') }}
      </Button>
    </form>
    <p
      v-if="failed"
      class="text-danger-500"
    >
      {{ t('step2.aiSplit.nameError') }}
    </p>
    <Button
      v-if="results.length > 1"
      size="sm"
      variant="secondary"
      block
      @click="openComparison"
    >
      {{ t('step2.aiSplit.compare') }}
    </Button>
    <LayerComparison
      v-if="comparing"
      :current="current"
      :results="results"
      :start="frame"
      :fps="player.playbackFps"
      @close="comparing = false"
    />
    <p
      v-if="current.available_frames && current.available_frames.length < current.frame_count"
      class="text-warning-400"
    >
      {{ t('step2.aiSplit.missingFrames') }}
    </p>
    <div
      v-if="statuses"
      class="space-y-1 rounded-md border border-dark-border p-2 text-gray-400"
    >
      <p class="font-medium text-gray-200">
        {{ t('step2.aiSplit.calibration') }}
      </p>
      <div class="flex flex-wrap gap-x-3 gap-y-1">
        <template
          v-for="(count, key) in counts"
          :key="key"
        >
          <span v-if="count">{{ t('step2.aiSplit.' + key, { count }) }}</span>
        </template>
      </div>
      <details v-if="review.length">
        <summary class="cursor-pointer text-warning-400">
          {{ t('step2.aiSplit.review') }} ({{ review.length }})
        </summary>
        <div class="mt-1 max-h-32 overflow-auto">
          <button
            v-for="name in review"
            :key="name"
            class="flex w-full items-center justify-between gap-1 rounded p-1 hover:bg-dark-surface"
            :class="{ 'text-white': name === frame }"
            @click="emit('preview', name)"
          >
            <span>{{ name }}</span>
            <span>{{ t('step2.aiSplit.' + (statuses[name] === 'unknown' ? 'noReport' : statuses[name])) }}</span>
          </button>
        </div>
      </details>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import { useI18n } from 'vue-i18n';
import { api } from '@/api';
import Button from '@/components/common/Button.vue';
import { usePlayerStore } from '@/stores/player';
import type { LayerResultRecord } from '@/types';
import LayerComparison from './LayerComparison.vue';

const props = defineProps<{ current: LayerResultRecord; results: LayerResultRecord[]; projectPath: string; frame: string }>();
const emit = defineEmits<{ rename: [name: string]; preview: [frame: string] }>();
const { t } = useI18n();
const player = usePlayerStore();
const draft = ref(props.current.name ?? '');
const failed = ref(false);
const saving = ref(false);
const comparing = ref(false);
const statuses = ref<Record<string, string>>();
const review = computed(() => props.current.frames.filter(name => !['refined', 'box_only'].includes(statuses.value?.[name] ?? '')));
const counts = computed(() => {
  const values = Object.values(statuses.value ?? {});
  const unavailable = values.filter(status => status === 'unknown').length;
  return {
    refined: values.filter(status => status === 'refined').length,
    box_only: values.filter(status => status === 'box_only').length,
    fallback: review.value.length - unavailable,
    unavailable,
  };
});

function openComparison() {
  player.pause();
  comparing.value = true;
}

async function save() {
  if (saving.value) return;
  saving.value = true;
  failed.value = false;
  try {
    const response = await api.seedream.renameLayerResult(props.projectPath, props.current.result_id, draft.value);
    if (response.success) {
      draft.value = response.data.name;
      emit('rename', draft.value);
    } else failed.value = true;
  } catch {
    failed.value = true;
  } finally {
    saving.value = false;
  }
}

onMounted(async () => {
  try {
    const response = await api.seedream.layerCalibration(props.projectPath, props.current.result_id);
    if (response.success) statuses.value = response.data;
  } catch {
    // Preview remains available on older bridges.
  }
});
</script>
