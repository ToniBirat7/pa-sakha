import type { Page } from '@playwright/test'
import { expect, newUser, test } from './helpers'

/** Installs a fake MediaRecorder, getUserMedia, AudioContext level meter, and speechSynthesis
 * in the page so the listening sheet can record `SAID:<words>` clips and speak replies in CI. */
async function installFakeVoice(page: Page) {
  await page.addInitScript(() => {
    const win = window as unknown as {
      __nextUtterance: string
      __spoken: { text: string; lang: string; voice: string }[]
      __speaking: boolean
    }
    win.__nextUtterance = 'What should I do first?'
    win.__spoken = []
    win.__speaking = false

    const fakeTrack = { stop() {} }
    const fakeStream = {
      getTracks: () => [fakeTrack],
      getAudioTracks: () => [fakeTrack],
    }

    if (!navigator.mediaDevices) {
      Object.defineProperty(navigator, 'mediaDevices', {
        value: {},
        configurable: true,
      })
    }
    navigator.mediaDevices.getUserMedia = async () => fakeStream as unknown as MediaStream

    class FakeAnalyser {
      fftSize = 32
      frequencyBinCount = 16
      getByteFrequencyData(arr: Uint8Array) {
        for (let i = 0; i < arr.length; i += 1) {
          arr[i] = 140
        }
      }
    }

    class FakeAudioContext {
      state = 'running'
      createMediaStreamSource() {
        return { connect() {} }
      }
      createAnalyser() {
        return new FakeAnalyser()
      }
      async close() {
        this.state = 'closed'
      }
    }

    Object.defineProperty(window, 'AudioContext', {
      value: FakeAudioContext,
      configurable: true,
    })

    class FakeMediaRecorder {
      state: 'inactive' | 'recording' = 'inactive'
      mimeType = 'audio/webm'
      ondataavailable: ((e: { data: Blob }) => void) | null = null
      onstop: (() => void) | null = null

      static isTypeSupported() {
        return true
      }

      start() {
        this.state = 'recording'
      }

      stop() {
        if (this.state === 'inactive') return
        this.state = 'inactive'
        const payload = win.__nextUtterance ? `SAID:${win.__nextUtterance}` : 'SILENCE'
        const blob = new Blob([payload], { type: 'audio/webm' })
        this.ondataavailable?.({ data: blob })
        this.onstop?.()
      }
    }

    Object.defineProperty(window, 'MediaRecorder', {
      value: FakeMediaRecorder,
      configurable: true,
    })

    class FakeUtterance {
      text: string
      lang = 'en-US'
      voice: unknown = null
      onstart: (() => void) | null = null
      onend: (() => void) | null = null
      onerror: (() => void) | null = null
      constructor(text: string) {
        this.text = text
      }
    }

    Object.defineProperty(window, 'SpeechSynthesisUtterance', {
      value: FakeUtterance,
      configurable: true,
    })

    let currentUtterance: FakeUtterance | null = null
    const fakeSynth = {
      // A network voice comes first, as Chrome lists them: it must never be used.
      getVoices: () => [
        { lang: 'en-US', name: 'Google US English', localService: false },
        { lang: 'en-US', name: 'Fake English', localService: true },
        { lang: 'ne-NP', name: 'Fake Nepali', localService: true },
      ],
      speak(u: FakeUtterance) {
        currentUtterance = u
        win.__speaking = true
        const voice = (u.voice as { name?: string } | null)?.name ?? ''
        win.__spoken.push({ text: u.text, lang: u.lang, voice })
        u.onstart?.()
      },
      cancel() {
        win.__speaking = false
        currentUtterance = null
      },
      finishCurrent() {
        win.__speaking = false
        const u = currentUtterance
        currentUtterance = null
        u?.onend?.()
      },
    }

    Object.defineProperty(window, 'speechSynthesis', {
      value: fakeSynth,
      configurable: true,
    })
  })
}

async function setNextUtterance(page: Page, words: string) {
  await page.evaluate((text) => {
    ;(window as unknown as { __nextUtterance: string }).__nextUtterance = text
  }, words)
}

test('listening sheet opens from any screen, records, speaks reply, answers questions by voice, and focuses Approve on approval', async ({
  page,
}) => {
  await installFakeVoice(page)
  await page.emulateMedia({ colorScheme: 'dark' })
  await newUser(page)

  // Seed one fact so the approval flow ("Forget what you know about Asha") has a fact to forget.
  await page.getByLabel('Capture').fill('Fact: Asha, role: sister.')
  await page.getByLabel('Capture').press('Enter')
  await expect(page.getByRole('region', { name: 'Last capture' })).toBeVisible()

  // The Talk button is visible on Today, Chat, Memory, and Settings.
  for (const navName of ['Today', 'Chat', 'Memory', 'Settings']) {
    await page.getByRole('link', { name: navName, exact: true }).click()
    await expect(page.getByRole('button', { name: 'Talk to Sakha' })).toBeVisible()
  }

  // Open the listening sheet on Today.
  await page.getByRole('link', { name: 'Today', exact: true }).click()
  await page.getByRole('button', { name: 'Talk to Sakha' }).click()
  const sheet = page.getByRole('dialog', { name: 'Talk to Sakha' })
  await expect(sheet).toBeVisible()
  await expect(sheet.getByRole('status')).toHaveText('Listening')
  await expect(sheet.getByRole('meter', { name: 'Audio level' })).toBeVisible()

  // Verify no horizontal overflow in dark mode with the sheet open.
  const overflowDark = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  )
  expect(overflowDark).toBeLessThanOrEqual(0)

  // 1. Speak a normal query ("What should I do first?").
  await setNextUtterance(page, 'What should I do first?')
  await sheet.getByRole('button', { name: 'Done speaking' }).click()
  await expect(sheet.getByTestId('voice-transcript')).toHaveText('What should I do first?')
  await expect(sheet.getByTestId('voice-reply')).toContainText('Start with the first thing')
  await expect(sheet.getByRole('status')).toHaveText('Speaking')

  // Verify speechSynthesis received the reply text.
  const spokenFirst = await page.evaluate(
    () => (window as unknown as { __spoken: { text: string }[] }).__spoken.at(-1)?.text ?? '',
  )
  expect(spokenFirst).toContain('Start with the first thing')
  const voiceUsed = await page.evaluate(
    () => (window as unknown as { __spoken: { voice: string }[] }).__spoken.at(-1)?.voice ?? '',
  )
  expect(voiceUsed).toBe('Fake English')

  // Stop speaking returns the sheet to Ready (idle).
  await sheet.getByRole('button', { name: 'Stop speaking' }).click()
  await expect(sheet.getByRole('status')).toHaveText('Ready')

  // 2. Ask an unclear request ("Move my meeting") by typing inside the sheet to trigger a QuestionCard.
  await sheet.getByLabel('Type to Sakha').fill('Move my meeting')
  await sheet.getByRole('button', { name: 'Send' }).click()
  await expect(sheet.getByRole('region', { name: 'Question: Which meeting' })).toBeVisible()

  // Verify the question and numbered options were read aloud.
  const spokenQuestion = await page.evaluate(
    () => (window as unknown as { __spoken: { text: string }[] }).__spoken.at(-1)?.text ?? '',
  )
  expect(spokenQuestion).toContain('Option 1: The dentist on Tuesday.')
  expect(spokenQuestion).toContain('Option 2: The review with Prakash.')

  // Answer the question card by speaking "पहिलो" (Devanagari for "the first one").
  await sheet.getByRole('button', { name: 'Listen again' }).click()
  await expect(sheet.getByRole('status')).toHaveText('Listening')
  await setNextUtterance(page, 'पहिलो')
  await sheet.getByRole('button', { name: 'Done speaking' }).click()
  await expect(sheet.getByTestId('voice-reply')).toContainText('Done: The dentist on Tuesday.')
  await expect(sheet.getByRole('region', { name: 'Question: Which meeting' })).toHaveCount(0)
  // The spoken choice answered the card and was not also sent as a chat message.
  const said = (await (await page.request.get('/v1/chat')).json()) as { text: string }[]
  expect(said.map((m) => m.text)).not.toContain('पहिलो')

  // 3. Trigger an ApprovalCard ("Forget what you know about Asha") and verify spoken "yes" only focuses Approve.
  await sheet.getByLabel('Type to Sakha').fill('Forget what you know about Asha')
  await sheet.getByRole('button', { name: 'Send' }).click()
  const approvalCard = sheet.getByRole('region', { name: 'Approve forget_fact' })
  await expect(approvalCard).toBeVisible()

  // Speak "हुन्छ" ("yes" in Nepali): it must NOT execute the approval; it focuses Approve and shows the hint.
  await sheet.getByRole('button', { name: 'Listen again' }).click()
  await setNextUtterance(page, 'हुन्छ')
  await sheet.getByRole('button', { name: 'Done speaking' }).click()
  await expect(approvalCard).toBeVisible()
  await expect(sheet.getByText('Tap Approve to confirm this action.')).toBeVisible()
  await expect(approvalCard.getByRole('button', { name: 'Approve' })).toBeFocused()

  // Physical tap on Approve executes the action.
  await approvalCard.getByRole('button', { name: 'Approve' }).click()
  await expect(approvalCard).toHaveCount(0)
  await expect(sheet.getByText('Done.')).toBeVisible()

  // 4. Switch to light mode and verify Escape closes the sheet cleanly.
  await page.emulateMedia({ colorScheme: 'light' })
  const overflowLight = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  )
  expect(overflowLight).toBeLessThanOrEqual(0)

  await page.keyboard.press('Escape')
  await expect(sheet).toHaveCount(0)
})
