import { describe, expect, it } from 'vitest'
import { contrast } from './contrast'
import { colors, contrastPairs, type Theme } from './tokens'

describe('contrast', () => {
  it('matches WCAG reference values', () => {
    expect(contrast('#000000', '#FFFFFF')).toBeCloseTo(21, 5)
    expect(contrast('#777777', '#FFFFFF')).toBeCloseTo(4.48, 2)
  })

  for (const theme of ['light', 'dark'] as Theme[]) {
    for (const [fg, bg] of contrastPairs) {
      it(`${theme}: ${fg} on ${bg} meets AA (4.5:1)`, () => {
        expect(contrast(colors[theme][fg], colors[theme][bg])).toBeGreaterThanOrEqual(4.5)
      })
    }
  }
})
