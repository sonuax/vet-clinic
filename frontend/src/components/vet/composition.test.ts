import { describe, expect, it } from 'vitest'
import { needsCompositionCheck } from './composition'

describe('needsCompositionCheck', () => {
  it('лише якщо є алергії й препарат або вакцина', () => {
    expect(needsCompositionCheck(['пеніцилін'], [{ kind: 'MEDICATION' }])).toBe(true)
    expect(needsCompositionCheck(['пеніцилін'], [{ kind: 'PROCEDURE' }, { kind: 'VACCINATION' }])).toBe(true)
    expect(needsCompositionCheck(['пеніцилін'], [{ kind: 'PROCEDURE' }])).toBe(false)
    expect(needsCompositionCheck(['пеніцилін'], [])).toBe(false)
    expect(needsCompositionCheck([], [{ kind: 'MEDICATION' }])).toBe(false)
    expect(needsCompositionCheck(undefined, [{ kind: 'MEDICATION' }])).toBe(false)
  })
})
