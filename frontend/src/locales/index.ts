import { ref } from 'vue'
import { createI18n } from 'vue-i18n'
import { initialPreference, resolveLocale, type Preference } from './preferences'
import zhCN from './zh-CN'
import en from './en'
import zhTW from './zh-TW'
import ja from './ja'
import ko from './ko'
import ru from './ru'
import es from './es'
import ptBR from './pt-BR'
import de from './de'
import fr from './fr'
import it from './it'
import vi from './vi'

const LOCALE_STORAGE_KEY = 'gam:locale'
export const preference = ref<Preference>('auto')
try {
  preference.value = initialPreference(localStorage, LOCALE_STORAGE_KEY)
} catch { /* Storage may be disabled. */ }

function effectiveLocale(value: Preference) {
  if (value !== 'auto') return value
  return resolveLocale(globalThis.navigator?.languages?.[0] || globalThis.navigator?.language)
}

const i18n = createI18n({
  legacy: false,
  locale: effectiveLocale(preference.value),
  fallbackLocale: 'en',
  messages: {
    'zh-CN': zhCN, en, 'zh-TW': zhTW, ja, ko, ru, es, 'pt-BR': ptBR, de, fr, it, vi,
  },
})

export default i18n

export function setLocale(value: Preference) {
  preference.value = value
  const locale = effectiveLocale(value)
  i18n.global.locale.value = locale
  if (globalThis.document?.documentElement) document.documentElement.lang = locale
  try {
    localStorage.setItem(LOCALE_STORAGE_KEY, value)
  } catch { /* Retain the in-memory preference. */ }
}

setLocale(preference.value)

export function getLocale() {
  return i18n.global.locale.value
}

export function toggleLocale() {
  setLocale(getLocale() === 'zh-CN' ? 'en' : 'zh-CN')
}
