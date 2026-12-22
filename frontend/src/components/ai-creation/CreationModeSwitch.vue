<template>
  <div
    class="relative inline-grid h-10 grid-cols-2 items-center rounded-xl border border-[#414141] bg-[#2d2d2d] p-1"
    role="group"
  >
    <span
      aria-hidden="true"
      class="creation-mode-indicator pointer-events-none absolute bottom-1 left-1 top-1 w-[calc(50%-0.25rem)] rounded-lg bg-primary transition-transform duration-200 ease-out motion-reduce:transition-none"
      :class="creationMode === 'video' ? 'translate-x-full' : 'translate-x-0'"
      data-test="creation-mode-indicator"
    />
    <button
      type="button"
      class="relative z-10 inline-flex h-8 items-center justify-center rounded-lg px-3 text-sm transition-colors duration-200"
      :class="creationMode === 'image' ? 'font-medium text-dark-bg' : 'text-gray-400 hover:text-white'"
      data-test="creation-mode-image"
      :data-tooltip="t('aiCreation.imageMode')"
      :aria-pressed="creationMode === 'image'"
      @click="emit('change-mode', 'image')"
    >
      <Image
        class="mr-1.5 h-4 w-4"
        aria-hidden="true"
      />
      {{ t('aiCreation.imageModeShort') }}
    </button>
    <button
      type="button"
      class="relative z-10 inline-flex h-8 items-center justify-center rounded-lg px-3 text-sm transition-colors duration-200"
      :class="creationMode === 'video' ? 'font-medium text-dark-bg' : 'text-gray-400 hover:text-white'"
      data-test="creation-mode-video"
      :data-tooltip="t('aiCreation.videoMode')"
      :aria-pressed="creationMode === 'video'"
      @click="emit('change-mode', 'video')"
    >
      <Clapperboard
        class="mr-1.5 h-4 w-4"
        aria-hidden="true"
      />
      {{ t('aiCreation.videoModeShort') }}
    </button>
  </div>
</template>

<script setup lang="ts">
import { Clapperboard, Image } from 'lucide-vue-next';
import { useI18n } from 'vue-i18n';
import type { CreationMode } from '@/stores/aiCreation';

defineProps<{
  creationMode: CreationMode;
}>();

const emit = defineEmits<{
  'change-mode': [mode: CreationMode];
}>();

const { t } = useI18n();
</script>
