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
      class="rounded-lg border-2 transition-all"
      :class="[
        compact ? 'size-6' : 'size-8',
        player.canvasBgColor === key ? 'border-primary scale-110' : 'border-dark-border hover:border-gray-500'
      ]"
      :style="{ backgroundColor: value }"
      :aria-label="key"
      :aria-pressed="player.canvasBgColor === key"
      @click="player.setCanvasBgColor(key)"
    />
  </div>
</template>

<script setup lang="ts">
import { useI18n } from 'vue-i18n';
import { usePlayerStore } from '@/stores/player';

defineProps<{ compact?: boolean }>();
const player = usePlayerStore();
const { t } = useI18n();
</script>
