import { defaultPalette, type PaletteName, palettes, themeCss } from '@pa-sakha/ui'

export type ThemeChoice = 'system' | 'light' | 'dark'

const KEY = 'pa-sakha-theme'
const PALETTE_KEY = 'pa-sakha-palette'
// Aurora until the person picks another (A-94).
const FIRST: PaletteName = defaultPalette

// A per-browser convenience only; storage can be blocked, so every access is guarded.
export function savedTheme(): ThemeChoice {
  try {
    const value = localStorage.getItem(KEY)
    return value === 'light' || value === 'dark' ? value : 'system'
  } catch {
    return 'system'
  }
}

/** The browser's bar (`theme-color`) in the background of what is showing: the page's, or
 * the voice home's while it is open, which is night in both themes (`data-night`). */
export function syncThemeColor(): void {
  const from = document.querySelector('[data-night]') ?? document.documentElement
  let meta = document.querySelector<HTMLMetaElement>('meta[name="theme-color"]')
  if (!meta) {
    meta = document.createElement('meta')
    meta.name = 'theme-color'
    document.head.append(meta)
  }
  const bg = getComputedStyle(from).getPropertyValue('--ps-bg').trim()
  if (bg) meta.content = bg
}

export function applyTheme(choice: ThemeChoice): void {
  if (choice === 'system') delete document.documentElement.dataset.theme
  else document.documentElement.dataset.theme = choice
  syncThemeColor()
  try {
    if (choice === 'system') localStorage.removeItem(KEY)
    else localStorage.setItem(KEY, choice)
  } catch {
    // the choice still applies to this page
  }
}

export function savedPalette(): PaletteName {
  try {
    const value = localStorage.getItem(PALETTE_KEY)
    return value && Object.hasOwn(palettes, value) ? (value as PaletteName) : FIRST
  } catch {
    return FIRST
  }
}

/** Writes the palette's CSS variables into one style element, replacing the last palette's. */
export function applyPalette(name: PaletteName): void {
  let style = document.getElementById('ps-palette')
  if (!style) {
    style = document.createElement('style')
    style.id = 'ps-palette'
    document.head.append(style)
  }
  style.textContent = themeCss(palettes[name])
  syncThemeColor()
  try {
    if (name === FIRST) localStorage.removeItem(PALETTE_KEY)
    else localStorage.setItem(PALETTE_KEY, name)
  } catch {
    // the palette still applies to this page
  }
}
