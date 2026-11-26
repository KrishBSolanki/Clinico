// Theme engine: turns a UI config into CSS custom properties on a root element.
// Components never hard-code colours; they read these variables through Tailwind.

import rawDefaults from '../../../clinic_hub/services/ui_defaults.json'
import { normalizeHex, onColor, toChannels } from './contrast'
import type { Mode, Palette, UIConfig } from './types'

export const FONT_STACKS: Record<string, string> = {
  system: "system-ui, -apple-system, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif",
  humanist: "Seravek, 'Gill Sans Nova', Ubuntu, Calibri, 'DejaVu Sans', source-sans-pro, sans-serif",
  geometric: "Avenir, Montserrat, Corbel, 'URW Gothic', source-sans-pro, sans-serif",
  classical: "Optima, Candara, 'Noto Sans', source-sans-pro, sans-serif",
  transitional: "Charter, 'Bitstream Charter', 'Sitka Text', Cambria, serif",
  'old-style': "'Iowan Old Style', 'Palatino Linotype', 'URW Palladio L', P052, serif",
  rounded:
    "ui-rounded, 'Hiragino Maru Gothic ProN', Quicksand, Comfortaa, Manjari, 'Arial Rounded MT', Calibri, source-sans-pro, sans-serif",
  mono: "ui-monospace, 'Cascadia Code', 'Source Code Pro', Menlo, Consolas, 'DejaVu Sans Mono', monospace",
}

const ON_KEYS = ['primary', 'secondary', 'accent', 'danger', 'success', 'warning', 'info']
const SHADOWS: Record<string, [string, string]> = {
  none: ['none', '0 8px 24px rgb(0 0 0 / 0.18)'],
  sm: ['0 1px 2px rgb(0 0 0 / 0.06)', '0 12px 32px rgb(0 0 0 / 0.16)'],
  md: ['0 2px 8px rgb(0 0 0 / 0.08)', '0 16px 40px rgb(0 0 0 / 0.2)'],
  lg: ['0 8px 24px rgb(0 0 0 / 0.12)', '0 24px 56px rgb(0 0 0 / 0.24)'],
}
const DENSITY: Record<string, { space: string; row: string; touch: string }> = {
  compact: { space: '0.5rem', row: '2rem', touch: '2.25rem' },
  comfortable: { space: '0.875rem', row: '2.5rem', touch: '2.75rem' },
  spacious: { space: '1.25rem', row: '3rem', touch: '3.25rem' },
}

/** Bundled defaults so the app is never unstyled, even if get_ui_config fails. */
export function defaultConfig(): UIConfig {
  const base = JSON.parse(JSON.stringify(rawDefaults)) as UIConfig
  base.fallback = true
  base.layout.landing_route = '/'
  return base
}

export function fontStack(name: string | undefined, fallback = FONT_STACKS.system): string {
  if (!name) return fallback
  return FONT_STACKS[name] ?? `'${name.replace(/[^A-Za-z0-9 -]/g, '')}', ${fallback}`
}

export function resolveMode(config: UIConfig, prefersDark: boolean): Mode {
  const choice = (config.user?.color_mode || 'system').toLowerCase()
  if (choice === 'dark') return 'dark'
  if (choice === 'light') return 'light'
  return prefersDark ? 'dark' : 'light'
}

export function cssVariables(config: UIConfig, mode: Mode): Record<string, string> {
  const fallback = defaultConfig()
  const palette: Palette = { ...fallback.tokens[mode], ...(config.tokens?.[mode] || {}) }
  const vars: Record<string, string> = {}
  for (const [key, value] of Object.entries(palette)) {
    const hex = normalizeHex(value)
    if (hex) vars[`--c-${key.replace(/_/g, '-')}`] = toChannels(hex)
  }
  for (const key of ON_KEYS) {
    const hex = normalizeHex(palette[key])
    if (hex && !vars[`--c-on-${key}`]) vars[`--c-on-${key}`] = toChannels(onColor(hex))
  }
  const typo = { ...fallback.typography, ...(config.typography || {}) }
  const shape = { ...fallback.shape, ...(config.shape || {}) }
  vars['--font-heading'] = typo.heading_stack || fontStack(typo.heading_font)
  vars['--font-body'] = typo.body_stack || fontStack(typo.body_font)
  vars['--text-base'] = `${typo.base_size}px`
  vars['--type-scale'] = String(typo.scale)
  vars['--weight-regular'] = String(typo.weight_regular)
  vars['--weight-medium'] = String(typo.weight_medium)
  vars['--weight-bold'] = String(typo.weight_bold)
  vars['--radius'] = `${shape.radius}px`
  vars['--border-width'] = `${shape.border_width}px`
  const [shadow, pop] = SHADOWS[shape.shadow] || SHADOWS.sm
  vars['--shadow'] = shadow
  vars['--shadow-pop'] = pop
  const density = DENSITY[shape.density] || DENSITY.comfortable
  vars['--space'] = density.space
  vars['--row-h'] = density.row
  vars['--touch'] = density.touch
  return vars
}

export function applyTheme(config: UIConfig, el: HTMLElement, mode: Mode): void {
  const vars = cssVariables(config, mode)
  for (const [k, v] of Object.entries(vars)) el.style.setProperty(k, v)
  el.dataset.mode = mode
  el.dataset.density = config.shape?.density || 'comfortable'
  el.dataset.nav = config.layout?.nav_style || 'rail'
}

/** Registers uploaded WOFF2 fonts (validated server side) with the FontFace API. */
export function loadFonts(config: UIConfig): void {
  if (typeof document === 'undefined' || !('fonts' in document) || typeof FontFace === 'undefined') return
  for (const f of config.fonts || []) {
    if (!/^\/(files|private\/files)\/[^"')]+\.woff2$/i.test(f.url)) continue
    try {
      const face = new FontFace(f.name, `url(${f.url}) format('woff2')`, { weight: f.weight, style: f.style })
      face
        .load()
        .then((loaded) => document.fonts.add(loaded))
        .catch(() => undefined)
    } catch {
      /* ignore invalid font */
    }
  }
}

export function badgeStyle(config: UIConfig, status: string): Record<string, string> {
  const s = config.status_styles?.[status] || defaultConfig().status_styles[status]
  if (!s) return {}
  const rgb = toChannels(normalizeHex(s.color) || '#777777')
  if (s.style === 'solid') return { background: `rgb(${rgb})`, color: `rgb(${toChannels(onColor(s.color))})` }
  if (s.style === 'outline') return { boxShadow: `inset 0 0 0 1.5px rgb(${rgb})`, color: `rgb(${rgb})` }
  return { background: `rgb(${rgb} / 0.14)`, color: `rgb(${rgb})` }
}
