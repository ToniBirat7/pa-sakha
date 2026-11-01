import { describe, expect, it } from 'vitest'
import { cssVar, themeCss } from './theme'
import { colors, palettes } from './tokens'

describe('themeCss', () => {
  const css = themeCss()
  it('defines every colour token for both themes', () => {
    for (const [name, value] of Object.entries(colors.light)) {
      expect(css).toContain(`${cssVar(name as keyof typeof colors.light).slice(4, -1)}: ${value};`)
    }
    for (const value of Object.values(colors.dark)) expect(css).toContain(value)
  })
  it('follows the system theme unless the page forces one', () => {
    expect(css).toContain('@media (prefers-color-scheme: dark)')
    expect(css).toContain(':root:not([data-theme="light"])')
    expect(css).toContain(':root[data-theme="dark"]')
  })
  it('keeps a data-night subtree dark in either theme', () => {
    const night = css.slice(css.indexOf('[data-night] {'))
    for (const value of Object.values(colors.dark)) expect(night).toContain(value)
  })
  it('writes the palette it is given', () => {
    const midnight = themeCss(palettes.midnight)
    expect(midnight).toContain(`--ps-bg: ${palettes.midnight.light.bg};`)
    expect(midnight).toContain(`--ps-bg: ${palettes.midnight.dark.bg};`)
    expect(midnight).not.toContain(`--ps-bg: ${colors.light.bg};`)
  })
})
