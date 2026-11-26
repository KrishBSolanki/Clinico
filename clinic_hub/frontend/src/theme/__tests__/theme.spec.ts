import { describe, expect, it } from 'vitest'
import { checkPalette, contrastRatio, normalizeHex, onColor, suggestAccessible, toChannels } from '../contrast'
import { applyTheme, badgeStyle, cssVariables, defaultConfig, fontStack, resolveMode } from '../engine'
import { applyFix, checkDraft, draftToConfig, emptyDraft } from '../preset'

describe('contrast', () => {
  it('normalises and validates hex', () => {
    expect(normalizeHex('#abc')).toBe('#AABBCC')
    expect(normalizeHex('0F6B63')).toBe('#0F6B63')
    expect(normalizeHex('red')).toBeNull()
    expect(normalizeHex('url(x)')).toBeNull()
  })
  it('matches the server contrast maths', () => {
    expect(contrastRatio('#000000', '#FFFFFF')).toBe(21)
    expect(contrastRatio('#777777', '#FFFFFF')).toBeCloseTo(4.48, 2)
  })
  it('suggests an accessible colour', () => {
    const fixed = suggestAccessible('#AAAAAA', '#FFFFFF')
    expect(contrastRatio(fixed, '#FFFFFF')).toBeGreaterThanOrEqual(4.5)
    const dark = suggestAccessible('#444444', '#111111')
    expect(contrastRatio(dark, '#111111')).toBeGreaterThanOrEqual(4.5)
  })
  it('picks readable text for brand colours', () => {
    expect(onColor('#0F6B63')).toBe('#FFFFFF')
    expect(onColor('#F5C04E')).toBe('#111111')
    expect(toChannels('#0F6B63')).toBe('15 107 99')
  })
  it('bundled default palettes pass AA in both modes', () => {
    const d = defaultConfig()
    expect(checkPalette('light', d.tokens.light)).toEqual([])
    expect(checkPalette('dark', d.tokens.dark)).toEqual([])
  })
})

describe('engine', () => {
  it('writes every token as CSS variables (no hard-coded colours)', () => {
    const vars = cssVariables(defaultConfig(), 'light')
    expect(vars['--c-primary']).toBe('15 107 99')
    expect(vars['--c-on-primary']).toBe('255 255 255')
    expect(vars['--radius']).toBe('10px')
    expect(vars['--font-heading']).toContain('Charter')
    expect(vars['--space']).toBeDefined()
  })
  it('falls back to defaults for missing tokens', () => {
    const cfg = defaultConfig()
    cfg.tokens.dark = { primary: '#123456' }
    const vars = cssVariables(cfg, 'dark')
    expect(vars['--c-primary']).toBe('18 52 86')
    expect(vars['--c-surface']).toBe(toChannels(defaultConfig().tokens.dark.surface))
  })
  it('applies to an element and resolves mode', () => {
    const el = document.createElement('div')
    const cfg = defaultConfig()
    applyTheme(cfg, el, 'dark')
    expect(el.dataset.mode).toBe('dark')
    expect(el.style.getPropertyValue('--c-background')).toBe(toChannels(cfg.tokens.dark.background))
    cfg.user.color_mode = 'system'
    expect(resolveMode(cfg, true)).toBe('dark')
    cfg.user.color_mode = 'light'
    expect(resolveMode(cfg, true)).toBe('light')
  })
  it('sanitises custom font names and builds badge styles', () => {
    expect(fontStack('Brand"; x:1')).toContain("'Brand x1'")
    expect(fontStack('mono')).toContain('monospace')
    const solid = badgeStyle({ ...defaultConfig(), status_styles: { X: { color: '#0F6B63', style: 'solid' } } }, 'X')
    expect(solid.background).toBe('rgb(15 107 99)')
  })
})

describe('preset draft', () => {
  it('converts a draft to a preview config and checks contrast', () => {
    const draft = emptyDraft('Test')
    draft.theme_tokens.light!.text = '#EEEEEE'
    draft.label_overrides.push({ source_label: 'Patient', target_label: 'Client' })
    draft.visibility_rules.push({ role: null, target_type: 'Menu', target: 'lab', hidden: 1 })
    draft.status_styles.push({ status: 'Completed', color: '#112233', style: 'Solid' })
    const cfg = draftToConfig(draft)
    expect(cfg.tokens.light.text).toBe('#EEEEEE')
    expect(cfg.labels.Patient).toBe('Client')
    expect(cfg.hidden.menu).toContain('lab')
    expect(cfg.status_styles.Completed.style).toBe('solid')
    const result = checkDraft(draft)
    expect(result.contrast.length).toBeGreaterThan(0)
    for (const issue of result.contrast) applyFix(draft, issue)
    expect(checkDraft(draft).contrast.filter((c) => c.mode === 'light')).toEqual([])
  })
  it('flags invalid colours', () => {
    const draft = emptyDraft('Bad')
    draft.theme_tokens.light!.primary = 'tomato'
    expect(checkDraft(draft).errors[0]).toContain('primary')
  })
})
