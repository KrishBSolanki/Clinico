import { defineStore } from 'pinia'
import { get, M, post } from '@/api/client'
import { setOverrides } from '@/i18n'
import { on } from '@/realtime/socket'
import { applyTheme, defaultConfig, loadFonts, resolveMode } from '@/theme/engine'
import type { Mode, UIConfig } from '@/theme/types'

function prefersDark(): boolean {
  return typeof window !== 'undefined' && !!window.matchMedia?.('(prefers-color-scheme: dark)').matches
}

export const useUI = defineStore('ui', {
  state: () => ({
    config: defaultConfig() as UIConfig,
    mode: 'light' as Mode,
    loaded: false,
    previewing: false,
    sidebarCollapsed: false,
  }),
  getters: {
    hiddenMenu: (s) => new Set(s.config.hidden?.menu || []),
    hiddenFields: (s) => new Set(s.config.hidden?.field || []),
    hiddenActions: (s) => new Set(s.config.hidden?.action || []),
    clinicName: (s) => s.config.branding?.clinic_name || 'Clinic',
  },
  actions: {
    apply(cfg?: UIConfig, target?: HTMLElement) {
      const config = cfg || this.config
      const el = target || document.documentElement
      this.mode = resolveMode(config, prefersDark())
      applyTheme(config, el, this.mode)
      setOverrides(config.labels)
      loadFonts(config)
      const fav = config.branding?.favicon
      const link = document.getElementById('clinic-favicon') as HTMLLinkElement | null
      if (fav && link) link.href = fav
      if (config.branding?.clinic_name) document.title = config.branding.clinic_name
    },
    async load(branch?: string) {
      try {
        const cfg = await get<UIConfig>(M.uiConfig, branch ? { branch } : {})
        this.config = cfg
      } catch {
        this.config = defaultConfig() // fallback: bundled tokens, never unstyled
      }
      if (!this.loaded) this.sidebarCollapsed = this.config.layout?.sidebar_default === 'collapsed'
      this.loaded = true
      if (!this.previewing) this.apply()
    },
    listen(getBranch: () => string) {
      on('clinic_ui_updated', () => this.load(getBranch()))
      window.matchMedia?.('(prefers-color-scheme: dark)').addEventListener?.('change', () => this.apply())
    },
    async setPreference(colorMode?: string, density?: string) {
      const res = await post(M.ui('set_user_preference'), { color_mode: colorMode, density })
      this.config.user.color_mode = (res.color_mode || 'System').toLowerCase()
      if (res.density && res.density !== 'Default') this.config.shape.density = res.density.toLowerCase()
      this.apply()
    },
    isHidden(kind: 'menu' | 'field' | 'action', key: string): boolean {
      return (this.config.hidden?.[kind] || []).includes(key)
    },
  },
})
