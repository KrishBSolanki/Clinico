export type Mode = 'light' | 'dark'
export type Palette = Record<string, string>

export interface Widget {
  widget: string
  enabled: boolean
  position: number
  width: number
  height: number
  roles: string[]
}

export interface StatusStyle {
  color: string
  style: 'soft' | 'solid' | 'outline'
}

export interface UIConfig {
  schema_version?: number
  version?: number
  fallback?: boolean
  presets?: string[]
  tokens: { light: Palette; dark: Palette }
  typography: {
    heading_font: string
    body_font: string
    base_size: number
    scale: number
    weight_regular: number
    weight_medium: number
    weight_bold: number
    heading_stack?: string
    body_stack?: string
  }
  shape: { radius: number; border_width: number; shadow: string; density: string }
  layout: {
    nav_style: 'rail' | 'topbar'
    sidebar_default: 'expanded' | 'collapsed'
    dashboard_columns: number
    landing: Record<string, string>
    landing_route?: string
  }
  branding: Record<string, string | null>
  widgets: Widget[]
  labels: Record<string, string>
  hidden: { menu: string[]; field: string[]; action: string[] }
  status_styles: Record<string, StatusStyle>
  user: { color_mode: string; density: string | null }
  settings: { allow_user_dark_mode: boolean; allow_user_density: boolean; maintenance_banner: string }
  fonts: Array<{ name: string; url: string; weight: string; style: string }>
}
