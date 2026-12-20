<template>
  <Listbox
    :model-value="preference"
    as="div"
    class="relative"
    @update:model-value="setLocale"
  >
    <ListboxButton
      class="control-tooltip control-tooltip--below flex p-2 rounded-lg hover:bg-dark-border text-gray-400 hover:text-white"
      :aria-label="labels[2] + ' · ' + labels[0]"
    >
      <Languages class="w-5 h-5" />
    </ListboxButton>
    <ListboxOptions
      class="absolute right-0 top-full z-50 mt-1 min-w-56 max-h-[calc(100vh-5rem)] overflow-y-auto rounded-lg border border-dark-border bg-dark-surface p-1 text-sm text-white shadow-xl focus:outline-none"
    >
      <ListboxOption
        v-for="code in options"
        :key="code"
        v-slot="{ active, selected }"
        as="template"
        :value="code"
      >
        <li
          :lang="code === 'auto' ? locale : code"
          class="flex cursor-pointer items-center justify-between gap-3 rounded px-3 py-2"
          :class="{ 'bg-dark-border': active }"
        >
          {{ code === 'auto' ? labels[1] : languages[code][0] }}
          <Check
            v-if="selected"
            class="h-4 w-4 shrink-0"
          />
        </li>
      </ListboxOption>
    </ListboxOptions>
  </Listbox>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { Listbox, ListboxButton, ListboxOption, ListboxOptions } from '@headlessui/vue'
import { Languages, Check } from 'lucide-vue-next'
import { preference, setLocale } from '@/locales'
import { languages, type Preference, type SupportedLocale } from '@/locales/preferences'

const { locale } = useI18n()
const labels = computed(() => languages[locale.value as SupportedLocale] || languages.en)
const options: Preference[] = ['auto', ...Object.keys(languages) as SupportedLocale[]]
</script>
