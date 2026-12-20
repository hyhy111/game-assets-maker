export const languages = {
  'zh-CN': ['简体中文', '跟随系统', '语言'],
  'zh-TW': ['繁體中文', '跟隨系統', '語言'],
  en: ['English', 'System default', 'Language'],
  ja: ['日本語', 'システム設定に従う', '言語'],
  ko: ['한국어', '시스템 설정 사용', '언어'],
  ru: ['Русский', 'Как в системе', 'Язык'],
  es: ['Español', 'Idioma del sistema', 'Idioma'],
  'pt-BR': ['Português (Brasil)', 'Idioma do sistema', 'Idioma'],
  de: ['Deutsch', 'Systemsprache', 'Sprache'],
  fr: ['Français', 'Langue du système', 'Langue'],
  it: ['Italiano', 'Lingua di sistema', 'Lingua'],
  vi: ['Tiếng Việt', 'Theo hệ thống', 'Ngôn ngữ'],
} as const

export type SupportedLocale = keyof typeof languages
export type Preference = SupportedLocale | 'auto'

export function resolveLocale(tag?: string): SupportedLocale {
  try {
    const { language, script, region } = new Intl.Locale((tag || '').replace(/_/g, '-'))
    if (language === 'zh') {
      if (script === 'Hans') return 'zh-CN'
      return script === 'Hant' || ['HK', 'TW', 'MO'].includes(region || '') ? 'zh-TW' : 'zh-CN'
    }
    if (language === 'pt') return 'pt-BR'
    if (Object.prototype.hasOwnProperty.call(languages, language)) return language as SupportedLocale
  } catch { /* Invalid WebView locale. */ }
  return 'en'
}

export function initialPreference(storage: Storage, key: string): Preference {
  const saved = storage.getItem(key)
  if (saved === 'auto' || (saved && Object.prototype.hasOwnProperty.call(languages, saved))) {
    return saved as Preference
  }
  const legacy = ['gam:auth:token', 'gam:auth:credentials', 'gam:auth:logged-out',
    'gam:stack-same-prompts', 'gam:recent-media-favorites'].some(name => name in storage)
  return legacy ? 'zh-CN' : 'auto'
}

export function subscriptionLanguage(locale: string) {
  return locale.startsWith('zh-') ? 'zh' : 'en'
}
