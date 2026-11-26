// i18n layer: Master UI label overrides -> Frappe translations -> source text.
import { ref } from 'vue'

const translations = ref<Record<string, string>>({})
const overrides = ref<Record<string, string>>({})

export function setTranslations(dict: Record<string, string> | null | undefined): void {
  translations.value = dict || {}
}

export function setOverrides(dict: Record<string, string> | null | undefined): void {
  overrides.value = dict || {}
}

function format(text: string, args: unknown[]): string {
  return text.replace(/\{(\d+)\}/g, (_m, i) => (args[Number(i)] !== undefined ? String(args[Number(i)]) : ''))
}

/** Translate a UI string. `{0}` placeholders are filled from args. */
export function t(text: string, ...args: unknown[]): string {
  const override = overrides.value[text]
  if (override) return format(override, args)
  const translated = translations.value[text] || text
  // terminology overrides also apply inside composed labels, e.g. "New Patient" -> "New Client"
  let out = translated
  for (const [src, dst] of Object.entries(overrides.value)) {
    if (src.length > 2 && out.includes(src)) out = out.split(src).join(dst)
  }
  return format(out, args)
}
