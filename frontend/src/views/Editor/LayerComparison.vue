<template>
  <div
    class="relative z-30 shrink-0 border-b border-dark-border bg-dark-surface p-2"
    role="group"
    :aria-label="t('step2.aiSplit.compare')"
    data-test="layer-comparison"
  >
    <div class="grid grid-cols-2 items-center gap-4">
      <div
        v-for="(item, side) in pair"
        :key="side"
        class="flex min-w-0 items-center gap-2"
      >
        <div class="min-w-0 flex-1 [&_button>span]:truncate">
          <Select
            :model-value="item.result_id"
            :options="options"
            :aria-label="t(side ? 'step2.aiSplit.rightVersion' : 'step2.aiSplit.leftVersion')"
            :data-test="side ? 'compare-right' : 'compare-left'"
            @update:model-value="choose(side, String($event))"
          />
        </div>
        <Button
          v-if="side === 1"
          variant="ghost"
          icon-only
          :tooltip="t('step2.aiSplit.closeCompare')"
          data-test="close-layer-comparison"
          @click="emit('close')"
        >
          <X class="h-5 w-5" />
        </Button>
      </div>
    </div>
    <div
      v-if="sourceWarning || hasGaps"
      class="mt-2 flex flex-wrap items-center gap-3 text-xs text-gray-300"
    >
      <div
        v-if="hasGaps && sharedFrames.length"
        class="flex gap-1 rounded-lg bg-dark-bg p-1"
      >
        <button
          v-for="all in [false, true]"
          :key="String(all)"
          type="button"
          class="rounded-md px-3 py-1.5"
          :class="showAll === all ? 'bg-primary/20 text-primary-200' : 'hover:bg-white/5'"
          :aria-pressed="showAll === all"
          @click="setShowAll(all)"
        >
          {{ t(all ? 'step2.aiSplit.allFrames' : 'step2.aiSplit.sharedFrames', {
            count: all ? allFrames.length : sharedFrames.length
          }) }}
        </button>
      </div>
      <span v-else-if="hasGaps">{{ t('step2.aiSplit.noSharedFrames') }}</span>
      <span
        v-if="sourceWarning"
        class="text-warning-400"
      >{{ sourceWarning }}</span>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import { useI18n } from 'vue-i18n';
import { X } from 'lucide-vue-next';
import Button from '@/components/common/Button.vue';
import Select from '@/components/common/Select.vue';
import { backgroundModelName } from '@/model-status';
import { usePlayerStore } from '@/stores/player';
import type { ComparisonResult } from '@/types';

const props = defineProps<{ current: ComparisonResult; results: ComparisonResult[]; start: string }>();
const emit = defineEmits<{ close: [] }>();
const { t } = useI18n();
const player = usePlayerStore();
const initialRight = props.results.filter(item => item.result_id !== props.current.result_id).pop();
const selected = ref([props.current.result_id, initialRight?.result_id ?? props.current.result_id]);
const pair = computed(() => selected.value.map(id => props.results.find(item => item.result_id === id) ?? props.current));
const options = computed(() => props.results.map(item => ({ value: item.result_id, label: label(item) })));
const sourceWarning = computed(() => {
  const [left, right] = pair.value;
  if (left.result_id === right.result_id) return '';
  if (!left.source_fingerprint || !right.source_fingerprint) return t('step2.aiSplit.unknownSource');
  return left.source_fingerprint !== right.source_fingerprint ? t('step2.aiSplit.differentSource') : '';
});

// Skipped frames keep their original filenames. Never shift later poses to fill a gap.
const allFrames = computed(() => [...new Set(pair.value.flatMap(item => item.frames))].sort());
const available = computed(() => pair.value.map(item => {
  const files = new Set(item.available_frames ?? item.frames);
  return new Set(item.frames.filter(name => files.has(name)));
}));
const sharedFrames = computed(() => allFrames.value.filter(name => available.value.every(names => names.has(name))));
const hasGaps = computed(() => sharedFrames.value.length !== allFrames.value.length);
const showAll = ref(false);
const timeline = computed(() => showAll.value || !sharedFrames.value.length ? allFrames.value : sharedFrames.value);
function frameIndex(name: string) {
  const next = timeline.value.findIndex(frame => frame >= name);
  return next < 0 ? Math.max(0, timeline.value.length - 1) : next;
}
const filename = computed(() => player.currentFrame?.filename ?? props.start);

function label(item: ComparisonResult) {
  const version = item.local_model
    ? [t('step3.localSource'), item.local_model === 'local' ? '' : backgroundModelName(item.local_model)]
    : [t('step2.aiSplit.title'), item.name || item.result_id];
  return [...version, item.frame_count + ' ' + t('step2.aiSplit.frames')].filter(Boolean).join(' · ');
}

function comparisonFrames() {
  const sourceIndices = new Map(player.comparison?.original.map((frame, i) => [frame.filename, frame.timeline_index ?? i]));
  return timeline.value.map((filename, index) => {
    const comparisonPaths = pair.value.map((item, side) =>
      available.value[side].has(filename) ? `${item.path}/${filename}` : '',
    );
    return {
      filename, index, name: filename, path: comparisonPaths[0] || comparisonPaths[1], comparisonPaths,
      sourceTimelineIndex: sourceIndices.get(filename),
    };
  });
}

function updateTimeline(name: string) {
  player.setComparisonFrames(comparisonFrames(), frameIndex(name));
}

function choose(side: number, id: string) {
  if (selected.value[side] === id) return;
  const name = filename.value;
  selected.value[side] = id;
  updateTimeline(name);
}

function setShowAll(value: boolean) {
  const name = filename.value;
  showAll.value = value;
  updateTimeline(name);
}

onMounted(() => updateTimeline(props.start));
</script>
