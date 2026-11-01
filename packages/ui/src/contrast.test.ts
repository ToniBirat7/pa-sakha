import { describe, expect, it } from 'vitest'
import { contrast } from './contrast'
import { contrastPairs, type PaletteName, palettes, type Theme } from './tokens'

describe('contrast', () => {
  it('matches WCAG reference values', () => {
    expect(contrast('#000000', '#FFFFFF')).toBeCloseTo(21, 5)
    expect(contrast('#777777', '#FFFFFF')).toBeCloseTo(4.48, 2)
  })

  for (const name of Object.keys(palettes) as PaletteName[]) {
    for (const theme of ['light', 'dark'] as Theme[]) {
      const colors = palettes[name][theme]
      for (const [fg, bg] of contrastPairs) {
        it(`${name} ${theme}: ${fg} on ${bg} meets AA (4.5:1)`, () => {
          expect(contrast(colors[fg], colors[bg])).toBeGreaterThanOrEqual(4.5)
        })
      }
    }
  }
})
