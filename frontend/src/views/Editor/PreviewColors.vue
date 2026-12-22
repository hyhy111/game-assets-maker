<template>
  <div
    class="flex gap-2"
    role="group"
    :aria-label="t('step2.previewBgColor')"
  >
    <button
      v-for="(value, key) in player.canvasBgColors"
      :key="key"
      type="button"
      class="control-tooltip grid place-items-center rounded-lg border-2 transition-all focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white"
      :class="[
        compact ? 'size-6' : 'size-8',
        player.canvasBgColor === key ? 'border-primary scale-110' : 'border-dark-border hover:border-gray-500'
      ]"
      :style="{ backgroundColor: value }"
      :aria-label="t(`previewColors.${key}`)"
      :aria-pressed="player.canvasBgColor === key"
      @click="player.setCanvasBgColor(key)"
    >
      <Check
        v-if="player.canvasBgColor === key"
        class="size-4 rounded-full bg-black/80 p-0.5 text-white"
        :stroke-width="3"
        aria-hidden="true"
      />
    </button>
  </div>
</template>

<script setup lang="ts">
import { Check } from 'lucide-vue-next';
import { useI18n } from 'vue-i18n';
import { usePlayerStore } from '@/stores/player';

defineProps<{ compact?: boolean }>();
const player = usePlayerStore();
const { t } = useI18n();
</script>
