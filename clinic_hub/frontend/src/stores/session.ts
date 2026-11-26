import { defineStore } from 'pinia'
import { get, M, setCsrfToken } from '@/api/client'
import { setTranslations } from '@/i18n'

export interface Boot {
  user: string
  is_guest: boolean
  full_name: string | null
  user_image: string | null
  roles: string[]
  is_staff: boolean
  is_portal: boolean
  site_name: string
  lang: string
  currency: string | null
  company: string | null
  features: Record<string, boolean>
  practitioner: string | null
  patient: string | null
  branches: string[]
  socketio_port?: number | null
  csrf_token?: string
}

export function readEmbeddedBoot(doc: Document = document): Boot | null {
  const el = doc.getElementById('clinic-boot')
  if (!el?.textContent || el.textContent.includes('{{')) return null
  try {
    return JSON.parse(el.textContent) as Boot
  } catch {
    return null
  }
}

const BRANCH_KEY = 'clinic_hub.branch'

export const useSession = defineStore('session', {
  state: () => ({ boot: null as Boot | null, branch: '' as string, loading: false }),
  getters: {
    roles: (s) => new Set(s.boot?.roles || []),
    isGuest: (s) => !s.boot || s.boot.is_guest,
    isAdmin: (s) => !!s.boot?.roles.some((r) => r === 'Clinic Admin' || r === 'System Manager'),
  },
  actions: {
    hasRole(...roles: string[]): boolean {
      if (!this.boot) return false
      if (this.isAdmin) return true
      return roles.some((r) => this.boot!.roles.includes(r))
    },
    feature(name: string): boolean {
      return !!this.boot?.features?.[name]
    },
    async load(): Promise<Boot> {
      this.loading = true
      try {
        const embedded = readEmbeddedBoot()
        this.boot = embedded ?? (await get<Boot>(M.boot))
        setCsrfToken(this.boot.csrf_token)
        try {
          this.branch = localStorage.getItem(BRANCH_KEY) || ''
        } catch {
          this.branch = ''
        }
        if (this.branch && !this.boot.branches.includes(this.branch)) this.branch = ''
        if (this.boot.lang && this.boot.lang !== 'en') {
          get<Record<string, string>>(M.translations, { lang: this.boot.lang })
            .then(setTranslations)
            .catch(() => undefined)
        }
        return this.boot
      } finally {
        this.loading = false
      }
    },
    setBranch(branch: string) {
      this.branch = branch
      try {
        localStorage.setItem(BRANCH_KEY, branch)
      } catch {
        /* storage unavailable */
      }
    },
  },
})
