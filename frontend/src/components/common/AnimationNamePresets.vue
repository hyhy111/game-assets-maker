<template>
  <div
    role="group"
    :aria-label="t('projectCreate.actionName')"
    class="flex flex-wrap gap-1.5"
  >
    <button
      v-for="name in presets"
      :key="name"
      type="button"
      class="rounded-md border px-2 py-1 text-xs transition-colors focus-visible:ring-2 focus-visible:ring-primary disabled:cursor-not-allowed disabled:opacity-50"
      :class="modelValue === name
        ? 'border-primary/40 bg-primary/15 text-primary'
        : 'border-dark-border text-gray-300 enabled:hover:border-gray-500 enabled:hover:text-white'"
      :aria-pressed="modelValue === name"
      :disabled="disabled"
      @click="emit('update:modelValue', name)"
    >
      {{ name }}
    </button>
  </div>
</template>

<script setup lang="ts">
import { useI18n } from 'vue-i18n';

defineProps<{
  modelValue: string;
  disabled?: boolean;
}>();
const emit = defineEmits<{
  'update:modelValue': [value: string];
}>();

const { t } = useI18n();
const presets = ['Idle', 'Walk', 'Run', 'Jump', 'Attack'];
</script>
