<template>
  <div class="space-y-2 text-xs">
    <Button
      v-if="results.length > 1"
      size="sm"
      :variant="player.comparison ? 'primary' : 'secondary'"
      block
      data-test="toggle-layer-comparison"
      :aria-pressed="!!player.comparison"
      @click="player.comparison ? player.closeComparison() : player.startComparison(current, results)"
    >
      {{ t(player.comparison ? 'step2.aiSplit.closeCompare' : 'step2.aiSplit.compare') }}
    </Button>
    <p
      v-if="current.available_frames && current.available_frames.length < current.frame_count"
      class="text-warning-400"
    >
      {{ t('step2.aiSplit.missingFrames') }}
    </p>
  </div>
</template>

<script setup lang="ts">
import { onBeforeUnmount } from 'vue';
import { useI18n } from 'vue-i18n';
import Button from '@/components/common/Button.vue';
import { usePlayerStore } from '@/stores/player';
import type { ComparisonResult } from '@/types';

defineProps<{ current: ComparisonResult; results: ComparisonResult[] }>();
const { t } = useI18n();
const player = usePlayerStore();
onBeforeUnmount(() => player.closeComparison());
</script>
