<template>
  <Listbox
    v-slot="{ open }"
    v-model="selectedValue"
  >
    <div class="relative">
      <ListboxButton
        ref="buttonRef"
        class="flex h-10 items-center overflow-hidden rounded-xl border border-[#414141] bg-[#2d2d2d] px-3 text-sm text-gray-200 transition-colors hover:border-[#555] hover:bg-[#353535] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary motion-reduce:!transition-none"
        :style="smoothStyle"
        :aria-label="label"
        :data-test="testId"
        @pointerdown="notifyOpening(open)"
        @keydown="onButtonKeydown($event, open)"
      >
        <span
          ref="contentRef"
          class="pointer-events-none inline-flex w-max items-center gap-2 whitespace-nowrap"
        >
          <Sparkles
            :size="15"
            class="text-gray-400"
            aria-hidden="true"
          />
          <span>{{ selectedLabel }}</span>
          <ChevronDown
            :size="14"
            class="text-[#777] transition-transform"
            :class="open ? 'rotate-180' : ''"
            aria-hidden="true"
          />
        </span>
      </ListboxButton>

      <Transition
        enter-active-class="transition duration-100 ease-out"
        enter-from-class="scale-95 opacity-0"
        enter-to-class="scale-100 opacity-100"
        leave-active-class="transition duration-75 ease-in"
        leave-from-class="scale-100 opacity-100"
        leave-to-class="scale-95 opacity-0"
      >
        <ListboxOptions
          class="absolute left-0 top-full z-40 mt-2 min-w-full overflow-hidden rounded-xl border border-[#3b3b3b] bg-[#1f1f1f] p-1 shadow-2xl shadow-black/50 focus:outline-none"
        >
          <ListboxOption
            v-for="option in options"
            :key="option.value"
            v-slot="{ active, selected }"
            as="template"
            :value="option.value"
            :disabled="option.disabled"
          >
            <li
              class="flex cursor-pointer items-center justify-between gap-4 rounded-lg px-3 py-2 text-sm whitespace-nowrap"
              :class="selected
                ? 'bg-primary/20 text-primary-200'
                : active
                  ? 'bg-[#303030] text-white'
                  : 'text-gray-400'"
            >
              <span :class="option.disabled ? 'opacity-50' : ''">
                <span class="flex items-center gap-2">
                  <span>{{ option.label }}</span>
                  <span
                    v-if="option.badge"
                    class="rounded-md border border-primary/30 bg-primary/15 px-1.5 py-0.5 text-[11px] font-medium leading-4 text-primary-200"
                    data-test="model-option-badge"
                  >{{ option.badge }}</span>
                </span>
                <small
                  v-if="option.reason"
                  class="block max-w-64 whitespace-normal text-gray-400"
                >{{ option.reason }}</small>
              </span>
              <Check
                v-if="selected"
                :size="14"
                class="text-primary-200"
                aria-hidden="true"
              />
            </li>
          </ListboxOption>
        </ListboxOptions>
      </Transition>
    </div>
  </Listbox>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue';
import { Listbox, ListboxButton, ListboxOption, ListboxOptions } from '@headlessui/vue';
import { Check, ChevronDown, Sparkles } from 'lucide-vue-next';
import { useSmoothWidth, type SmoothWidthTarget } from '@/composables/useSmoothWidth';
import type { ModelOption } from '@/platform-models';

const props = defineProps<{
  modelValue: string;
  options: ModelOption[];
  label: string;
  disabled?: boolean;
  reason?: string;
  testId: string;
}>();

const emit = defineEmits<{
  'update:modelValue': [value: string];
  open: [];
}>();

const OPENING_KEYS = new Set(['Enter', ' ', 'ArrowDown', 'ArrowUp']);

function notifyOpening(currentlyOpen: boolean) {
  if (!currentlyOpen) emit('open');
}

function onButtonKeydown(event: KeyboardEvent, currentlyOpen: boolean) {
  if (!currentlyOpen && OPENING_KEYS.has(event.key)) {
    emit('open');
  }
}

const buttonRef = ref<SmoothWidthTarget>(null);
const contentRef = ref<HTMLElement | null>(null);
const { smoothStyle } = useSmoothWidth(buttonRef, contentRef);

const selectedValue = computed({
  get: () => props.modelValue,
  set: (value: string) => { if (!props.options.find(option => option.value === value)?.disabled) emit('update:modelValue', value); },
});

const selectedLabel = computed(() => (
  props.options.find(option => option.value === props.modelValue)?.label ?? props.modelValue
));
</script>
