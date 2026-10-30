import { describe, expect, it } from 'vitest'
import { reportConsent, reportLine, reportReadLine, reportReasons } from './trust'

describe('reply reporting words', () => {
  it('offers the four server reasons as one choice', () => {
    expect(reportReasons.map((item) => item.value)).toEqual([
      'offensive',
      'wrong',
      'unsafe',
      'other',
    ])
    expect(reportReasons.map((item) => item.label)).toEqual([
      'Offensive',
      'Wrong',
      'Unsafe',
      'Other',
    ])
  })

  it('names the one reply consent and the recorded reads', () => {
    expect(reportConsent).toContain('this one reply and your note')
    expect(reportConsent).toContain('nothing else from your chats or memory')
    expect(reportConsent).toContain('Settings under debug sharing')
    expect(reportConsent).toContain('never read')
    const report = {
      id: 'report-1',
      message_id: 'message-1',
      reason: 'unsafe',
      at: '2026-10-20T09:00:00Z',
      crisis: false,
      read: true,
    }
    expect(reportLine(report)).toContain('Unsafe - ')
    expect(reportLine(report)).toContain('read by the team')
    expect(reportLine({ ...report, crisis: true })).toContain('never readable')
    expect(reportLine({ ...report, crisis: true })).not.toContain('read by the team')
    expect(
      reportReadLine({
        report_id: report.id,
        operator: 'Asha',
        reason: 'Check reply',
        at: report.at,
      }),
    ).toContain('Report read by Asha: Check reply')
  })
})
