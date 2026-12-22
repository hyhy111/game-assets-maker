<template>
  <div class="space-y-2">
    <label
      v-if="label"
      :for="inputId"
      class="block text-sm font-medium text-gray-300"
    >
      {{ label }}
    </label>
    <div class="relative">
      <input
        :id="inputId"
        ref="inputRef"
        :aria-label="ariaLabel"
        :type="type"
        :value="modelValue"
        :placeholder="placeholder"
        :disabled="disabled"
        :readonly="readonly"
        :list="list"
        :min="min"
        :max="max"
        :autocomplete="autocomplete"
        :class="[
          'w-full py-2 bg-dark-surface border border-dark-border rounded-lg text-gray-100 placeholder-gray-500 focus:outline-none focus:ring-2 focus:ring-primary focus:border-transparent disabled:opacity-50 disabled:cursor-not-allowed',
          type === 'number' && !disabled && !readonly ? 'h-[50px] pl-1 pr-7 text-center' : 'px-3'
        ]"
        @input="onInput"
        @change="$emit('change', $event)"
        @blur="$emit('blur', $event)"
        @focus="$emit('focus', $event)"
        @keydown="onKeydown"
      >
      <!-- Custom number spinner -->
      <div
        v-if="type === 'number' && !disabled && !readonly"
        class="absolute inset-y-px right-px flex flex-col divide-y divide-dark-border border-l border-dark-border"
      >
        <button
          type="button"
          class="grid size-6 place-items-center rounded-tr-md text-gray-400 transition-colors hover:bg-dark-border hover:text-white focus-visible:ring-2 focus-visible:ring-primary"
          :aria-label="t('common.increase', { label: ariaLabel || label || t('common.value') })"
          @mousedown.prevent
          @click="step(1)"
        >
          <ChevronUp class="size-4" />
        </button>
        <button
          type="button"
          class="grid size-6 place-items-center rounded-br-md text-gray-400 transition-colors hover:bg-dark-border hover:text-white focus-visible:ring-2 focus-visible:ring-primary"
          :aria-label="t('common.decrease', { label: ariaLabel || label || t('common.value') })"
          @mousedown.prevent
          @click="step(-1)"
        >
          <ChevronDown class="size-4" />
        </button>
      </div>
      <div
        v-if="$slots.suffix"
        class="absolute inset-y-0 right-0 pr-3 flex items-center pointer-events-none"
      >
        <slot name="suffix" />
      </div>
    </div>
    <p
      v-if="error"
      class="text-sm text-danger"
    >
      {{ error }}
    </p>
    <p
      v-else-if="hint"
      class="text-sm text-gray-500"
    >
      {{ hint }}
    </p>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue';
import { ChevronUp, ChevronDown } from 'lucide-vue-next';
import { useI18n } from 'vue-i18n';

const props = defineProps<{
  modelValue: string | number;
  type?: string;
  label?: string;
  ariaLabel?: string;
  placeholder?: string;
  hint?: string;
  error?: string;
  disabled?: boolean;
  readonly?: boolean;
  list?: string;
  min?: string | number;
  max?: string | number;
  autocomplete?: string;
}>();

const emit = defineEmits<{
  'update:modelValue': [value: string | number];
  change: [event: Event];
  blur: [event: Event];
  focus: [event: Event];
}>();

const { t } = useI18n();
const inputId = computed(() => `input-${Math.random().toString(36).substr(2, 9)}`);
const inputRef = ref<HTMLInputElement | null>(null);

function onInput(event: Event) {
  const target = event.target as HTMLInputElement;
  let value: string | number = target.value;

  if (props.type === 'number') {
    value = value === '' ? '' : Number(value);
  }

  emit('update:modelValue', value);
}

function onKeydown(event: KeyboardEvent) {
  // Blur input on Enter key to confirm input
  if (event.key === 'Enter') {
    const target = event.target as HTMLInputElement;
    target.blur();
  }
}

function step(delta: number) {
  if (!inputRef.value) return;
  inputRef.value.stepUp(delta);
  inputRef.value.dispatchEvent(new Event('input'));
  inputRef.value.dispatchEvent(new Event('change'));
  // Update v-model
  let value: string | number = inputRef.value.value;
  if (props.type === 'number') {
    value = value === '' ? '' : Number(value);
  }
  emit('update:modelValue', value);
}
</script>

<style scoped>
/* Hide default number spinner arrows */
input[type="number"]::-webkit-inner-spin-button,
input[type="number"]::-webkit-outer-spin-button {
  -webkit-appearance: none;
  margin: 0;
}

/* Firefox */
input[type="number"] {
  -moz-appearance: textfield;
}
</style>
