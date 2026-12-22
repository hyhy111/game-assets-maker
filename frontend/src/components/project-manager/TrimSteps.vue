<template>
  <ol class="flex items-center justify-center gap-3 text-sm">
    <li
      v-for="(label, index) in ['reference', 'compare', 'result']"
      :key="label"
      class="flex items-center gap-2"
      :class="index + 1 === step ? 'text-primary' : 'text-gray-400'"
      :aria-current="index + 1 === step ? 'step' : undefined"
    >
      <span
        v-if="index"
        class="mr-1 h-px w-6 bg-white/15 sm:w-12"
      />
      <span
        class="grid h-6 w-6 place-items-center rounded-full text-xs"
        :class="index + 1 === step ? 'bg-primary text-black' : 'bg-white/10'"
      >
        <Check
          v-if="index + 1 < step"
          class="h-4 w-4"
        />
        <template v-else>{{ index + 1 }}</template>
      </span>
      {{ t('calibration.' + label) }}
    </li>
  </ol>
</template>

<script setup lang="ts">
import { Check } from 'lucide-vue-next';
import { useI18n } from 'vue-i18n';

defineProps<{ step: number }>();
const { t } = useI18n();
</script>
