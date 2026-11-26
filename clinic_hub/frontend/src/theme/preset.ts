// Preset draft (the Master UI Panel's editing model) <-> UI config used for live preview.
import { checkPalette, normalizeHex, type ContrastIssue } from './contrast'
import { defaultConfig } from './engine'
import type { Palette, UIConfig } from './types'

export interface PresetDraft {
  name?: string
  preset_name: string
  description?: string
  scope: 'Global' | 'Branch' | 'Role'
  branch?: string | null
  role?: string | null
  is_active?: number
  version_number?: number
  modified?: string
  activate_on?: string | null
  theme_tokens: { light?: Palette; dark?: Palette; typography?: Record<string, any>; shape?: Record<string, any> }
  layout_options: Record<string, any>
  widgets: Array<{
    widget: string
    role?: string | null
    enabled: number | boolean
    position: number
    width: number
    height: number
  }>
  label_overrides: Array<{ source_label: string; target_label: string; language?: string | null }>
  visibility_rules: Array<{
    role?: string | null
    target_type: 'Menu' | 'Field' | 'Action'
    target: string
    hidden: number | boolean
  }>
  status_styles: Array<{ status: string; color: string; style: string }>
  clinic_name?: string | null
  logo_light?: string | null
  logo_dark?: string | null
  favicon?: string | null
  hero_image?: string | null
  print_header_image?: string | null
}

export function emptyDraft(name = ''): PresetDraft {
  const d = defaultConfig()
  return {
    preset_name: name,
    scope: 'Role',
    theme_tokens: {
      light: { ...d.tokens.light },
      dark: { ...d.tokens.dark },
      typography: { ...d.typography },
      shape: { ...d.shape },
    },
    layout_options: { ...d.layout },
    widgets: [],
    label_overrides: [],
    visibility_rules: [],
    status_styles: [],
  }
}

/** The config the preview pane renders: defaults overlaid with the draft (one layer). */
export function draftToConfig(draft: PresetDraft, base: UIConfig = defaultConfig(), roles: string[] = []): UIConfig {
  const cfg: UIConfig = JSON.parse(JSON.stringify(base))
  const tk = draft.theme_tokens || {}
  cfg.tokens = { light: { ...cfg.tokens.light, ...(tk.light || {}) }, dark: { ...cfg.tokens.dark, ...(tk.dark || {}) } }
  cfg.typography = { ...cfg.typography, ...(tk.typography || {}) }
  delete cfg.typography.heading_stack
  delete cfg.typography.body_stack
  cfg.shape = { ...cfg.shape, ...(tk.shape || {}) }
  cfg.layout = { ...cfg.layout, ...(draft.layout_options || {}) }
  if (draft.widgets?.length) {
    cfg.widgets = draft.widgets
      .filter((w) => !w.role || roles.length === 0 || roles.includes(w.role))
      .map((w) => ({
        widget: w.widget,
        enabled: !!w.enabled,
        position: w.position,
        width: w.width,
        height: w.height,
        roles: w.role ? [w.role] : [],
      }))
      .sort((a, b) => a.position - b.position)
  }
  cfg.labels = {
    ...cfg.labels,
    ...Object.fromEntries((draft.label_overrides || []).map((l) => [l.source_label, l.target_label])),
  }
  for (const s of draft.status_styles || [])
    cfg.status_styles[s.status] = { color: s.color, style: (s.style || 'Soft').toLowerCase() as any }
  const hidden = { menu: [...cfg.hidden.menu], field: [...cfg.hidden.field], action: [...cfg.hidden.action] }
  for (const r of draft.visibility_rules || [])
    if (r.hidden) hidden[r.target_type.toLowerCase() as 'menu'].push(r.target)
  cfg.hidden = hidden
  for (const key of ['clinic_name', 'logo_light', 'logo_dark', 'favicon', 'hero_image', 'print_header_image'] as const)
    if (draft[key]) cfg.branding[key] = draft[key] as string
  return cfg
}

export interface DraftCheck {
  errors: string[]
  contrast: ContrastIssue[]
}

/** Client-side pre-check for instant feedback. The server re-validates on save. */
export function checkDraft(draft: PresetDraft): DraftCheck {
  const errors: string[] = []
  for (const mode of ['light', 'dark'] as const) {
    for (const [k, v] of Object.entries(draft.theme_tokens?.[mode] || {}))
      if (!normalizeHex(v)) errors.push(`${mode}.${k}: ${v} is not a hex colour`)
  }
  const cfg = draftToConfig(draft)
  const contrast = [...checkPalette('light', cfg.tokens.light), ...checkPalette('dark', cfg.tokens.dark)]
  for (const s of draft.status_styles || [])
    if (!normalizeHex(s.color)) errors.push(`status ${s.status}: invalid colour`)
  return { errors, contrast }
}

export function applyFix(draft: PresetDraft, issue: ContrastIssue): void {
  const mode = issue.mode as 'light' | 'dark'
  draft.theme_tokens[mode] = { ...(draft.theme_tokens[mode] || {}), [issue.token]: issue.suggestion }
}
