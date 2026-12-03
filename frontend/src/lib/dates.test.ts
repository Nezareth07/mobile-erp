import { describe, expect, it } from 'vitest'
import { dateInputToIso } from './dates'

describe('dateInputToIso', () => {
  it('keeps the picked LOCAL day and uses the current local time', () => {
    const now = new Date(2026, 10, 30, 11, 41, 4) // 30 nov 2026, 11:41:04 local

    const result = new Date(dateInputToIso('2026-11-30', now))

    expect(result.getFullYear()).toBe(2026)
    expect(result.getMonth()).toBe(10)
    expect(result.getDate()).toBe(30)
    expect(result.getHours()).toBe(11)
    expect(result.getMinutes()).toBe(41)
  })

  it('never shifts the day backwards (the old midnight-UTC bug)', () => {
    const lateNight = new Date(2026, 10, 30, 23, 59, 0)
    const earlyMorning = new Date(2026, 10, 30, 0, 5, 0)

    expect(new Date(dateInputToIso('2026-11-30', lateNight)).getDate()).toBe(30)
    expect(new Date(dateInputToIso('2026-11-30', earlyMorning)).getDate()).toBe(30)
  })

  it('keeps a past picked day with the current time', () => {
    const now = new Date(2026, 10, 30, 15, 0, 0)

    const result = new Date(dateInputToIso('2026-08-01', now))

    expect(result.getMonth()).toBe(7)
    expect(result.getDate()).toBe(1)
    expect(result.getHours()).toBe(15)
  })
})
