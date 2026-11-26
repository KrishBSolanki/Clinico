// WCAG contrast maths. Mirrors clinic_hub/services/theme.py (the server re-validates on save).

export const MIN_CONTRAST = 4.5
const HEX = /^#?([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$/

export function normalizeHex(value: unknown): string | null {
  if (typeof value !== 'string') return null
  const m = HEX.exec(value.trim())
  if (!m) return null
  let h = m[1]
  if (h.length === 3)
    h = h
      .split('')
      .map((c) => c + c)
      .join('')
  return '#' + h.toUpperCase()
}

export function hexToRgb(value: string): [number, number, number] {
  const h = normalizeHex(value)
  if (!h) throw new Error('Invalid colour ' + value)
  return [parseInt(h.slice(1, 3), 16), parseInt(h.slice(3, 5), 16), parseInt(h.slice(5, 7), 16)]
}

export function rgbToHex(rgb: [number, number, number]): string {
  return (
    '#' +
    rgb
      .map((c) =>
        Math.max(0, Math.min(255, Math.round(c)))
          .toString(16)
          .padStart(2, '0'),
      )
      .join('')
      .toUpperCase()
  )
}

export function luminance(value: string): number {
  const ch = (c: number) => {
    const s = c / 255
    return s <= 0.03928 ? s / 12.92 : Math.pow((s + 0.055) / 1.055, 2.4)
  }
  const [r, g, b] = hexToRgb(value)
  return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)
}

export function contrastRatio(fg: string, bg: string): number {
  const a = luminance(fg)
  const b = luminance(bg)
  const ratio = (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05)
  return Math.round(ratio * 100) / 100
}

function mix(a: string, b: string, t: number): string {
  const ra = hexToRgb(a)
  const rb = hexToRgb(b)
  return rgbToHex([ra[0] + (rb[0] - ra[0]) * t, ra[1] + (rb[1] - ra[1]) * t, ra[2] + (rb[2] - ra[2]) * t])
}

/** Closest colour to `fg` (mixed toward black or white) reaching `target` on `bg`. */
export function suggestAccessible(fg: string, bg: string, target = MIN_CONTRAST): string {
  const f = normalizeHex(fg)
  const b = normalizeHex(bg)
  if (!f || !b) throw new Error('Invalid colour')
  if (contrastRatio(f, b) >= target) return f
  const toward = luminance(b) > 0.179 ? '#000000' : '#FFFFFF'
  for (let step = 1; step <= 100; step++) {
    const candidate = mix(f, toward, step / 100)
    if (contrastRatio(candidate, b) >= target) return candidate
  }
  return toward
}

export function onColor(bg: string): string {
  const dark = '#111111'
  const light = '#FFFFFF'
  return contrastRatio(dark, bg) >= contrastRatio(light, bg) ? dark : light
}

export function toChannels(value: string): string {
  return hexToRgb(value).join(' ')
}

export interface ContrastIssue {
  mode: string
  token: string
  against: string
  ratio: number
  required: number
  suggestion: string
}

export const CONTRAST_PAIRS: Array<[string, string]> = [
  ['text', 'background'],
  ['text', 'surface'],
  ['muted', 'surface'],
  ['muted', 'background'],
]

/** One colour that passes against every background in `bgs` (fixes are applied in turn until stable). */
export function suggestForAll(fg: string, bgs: string[], target = MIN_CONTRAST): string {
  let current = fg
  for (let round = 0; round < 4; round++) {
    for (const bg of bgs) current = suggestAccessible(current, bg, target)
    if (bgs.every((bg) => contrastRatio(current, bg) >= target)) return current
  }
  return current
}

export function checkPalette(mode: string, palette: Record<string, string>): ContrastIssue[] {
  const out: ContrastIssue[] = []
  for (const [fg, bg] of CONTRAST_PAIRS) {
    const f = normalizeHex(palette[fg])
    const b = normalizeHex(palette[bg])
    if (!f || !b) continue
    const ratio = contrastRatio(f, b)
    if (ratio < MIN_CONTRAST) {
      const bgs = CONTRAST_PAIRS.filter(([x]) => x === fg)
        .map(([, y]) => normalizeHex(palette[y]))
        .filter((x): x is string => !!x)
      out.push({ mode, token: fg, against: bg, ratio, required: MIN_CONTRAST, suggestion: suggestForAll(f, bgs) })
    }
  }
  return out
}
