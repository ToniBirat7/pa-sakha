import type { Page, WebSocket } from '@playwright/test'
import { expect, go, newUser, openLive, test } from './helpers'

type Win = {
  __nextUtterance: string
  __level: number
  __holdSpeech: boolean
  __spoken: { text: string; lang: string; voice: string; shown: string; at: number }[]
}

/** A fake microphone, level, recorder and speech in the page: a clip is `SAID:<words>` (the
 * e2e server hears those words), the level is `__level` (0 to 1), and what is spoken is kept
 * in `__spoken`. Each utterance ends after 30 ms unless `__holdSpeech` keeps it going. */
async function installFakeVoice(page: Page) {
  await page.addInitScript(() => {
    const win = window as unknown as Win
    win.__nextUtterance = 'What should I do first?'
    win.__level = 0.5
    win.__holdSpeech = false
    win.__spoken = []

    const track = { stop() {} }
    const stream = { getTracks: () => [track], getAudioTracks: () => [track] }
    if (!navigator.mediaDevices) {
      Object.defineProperty(navigator, 'mediaDevices', { value: {}, configurable: true })
    }
    navigator.mediaDevices.getUserMedia = async () => stream as unknown as MediaStream

    class FakeAnalyser {
      fftSize = 512
      frequencyBinCount = 256
      getByteTimeDomainData(samples: Uint8Array) {
        for (let i = 0; i < samples.length; i += 1) {
          samples[i] = 128 + Math.round((i % 2 ? 1 : -1) * win.__level * 127)
        }
      }
      getByteFrequencyData(samples: Uint8Array) {
        samples.fill(0)
      }
    }
    class FakeAudioContext {
      state = 'running'
      destination = {}
      audioWorklet = { addModule: async () => {} }
      createMediaStreamSource() {
        return { connect() {} }
      }
      createAnalyser() {
        return new FakeAnalyser()
      }
      createGain() {
        return { gain: { value: 1 }, connect() {} }
      }
      async close() {
        this.state = 'closed'
      }
    }
    Object.defineProperty(window, 'AudioContext', { value: FakeAudioContext, configurable: true })
    // The live socket's frames: what is said, as one frame of `SAID:<words>` bytes.
    class FakeAudioWorkletNode {
      port: { onmessage: ((e: { data: ArrayBuffer }) => void) | null } = { onmessage: null }
      constructor() {
        const payload = win.__nextUtterance ? `SAID:${win.__nextUtterance}` : 'SILENCE'
        setTimeout(
          () => this.port.onmessage?.({ data: new TextEncoder().encode(payload).buffer }),
          5,
        )
      }
      connect() {}
    }
    Object.defineProperty(window, 'AudioWorkletNode', {
      value: FakeAudioWorkletNode,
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
      given = false
      start() {
        this.state = 'recording'
        this.given = false
      }
      // The clip so far, at a pause; the clip at the end then adds nothing more.
      requestData() {
        this.given = true
        const payload = win.__nextUtterance ? `SAID:${win.__nextUtterance}` : 'SILENCE'
        setTimeout(() => this.ondataavailable?.({ data: new Blob([payload]) }), 0)
      }
      stop() {
        if (this.state === 'inactive') return
        this.state = 'inactive'
        const payload = win.__nextUtterance ? `SAID:${win.__nextUtterance}` : 'SILENCE'
        if (!this.given)
          this.ondataavailable?.({ data: new Blob([payload], { type: 'audio/webm' }) })
        this.onstop?.()
      }
    }
    Object.defineProperty(window, 'MediaRecorder', { value: FakeMediaRecorder, configurable: true })

    class FakeUtterance {
      text: string
      lang = 'en-US'
      voice: unknown = null
      onstart: (() => void) | null = null
      onend: (() => void) | null = null
      onerror: (() => void) | null = null
      onboundary: (() => void) | null = null
      constructor(text: string) {
        this.text = text
      }
    }
    Object.defineProperty(window, 'SpeechSynthesisUtterance', {
      value: FakeUtterance,
      configurable: true,
    })
    Object.defineProperty(window, 'speechSynthesis', {
      configurable: true,
      value: {
        // A network voice comes first, as Chrome lists them: it must never be used.
        getVoices: () => [
          { lang: 'en-US', name: 'Google US English', localService: false },
          { lang: 'en-US', name: 'Fake English', localService: true },
          { lang: 'ne-NP', name: 'Fake Nepali', localService: true },
        ],
        speak(u: FakeUtterance) {
          const voice = (u.voice as { name?: string } | null)?.name ?? ''
          const shown = document.querySelector('[data-testid="voice-reply"]')?.textContent ?? ''
          win.__spoken.push({ text: u.text, lang: u.lang, voice, shown, at: performance.now() })
          u.onstart?.()
          if (!win.__holdSpeech) setTimeout(() => u.onend?.(), 30)
        },
        cancel() {},
      },
    })
  })
}

const say = (page: Page, words: string) =>
  page.evaluate((text) => {
    ;(window as unknown as Win).__nextUtterance = text
  }, words)

const level = (page: Page, value: number) =>
  page.evaluate((v) => {
    ;(window as unknown as Win).__level = v
  }, value)

const holdSpeech = (page: Page, hold: boolean) =>
  page.evaluate((h) => {
    ;(window as unknown as Win).__holdSpeech = h
  }, hold)

const spoken = (page: Page) =>
  page.evaluate(() => (window as unknown as Win).__spoken.map((s) => s.text).join(' '))

test('the voice home listens, speaks, takes a spoken choice and only a held approval', async ({
  page,
}) => {
  // Three journeys in one, 12 s on a quiet machine: past 30 s when other projects' containers
  // load it (three gates in a row on 2026-11-04), so it gets three times the usual limit.
  test.slow()
  await installFakeVoice(page)
  await page.emulateMedia({ colorScheme: 'dark' })
  await newUser(page)

  // A fact for the approval below ("Forget what you know about Asha") to forget.
  await page.getByLabel('Capture').fill('Fact: Asha, role: sister.')
  await page.getByLabel('Capture').press('Enter')
  await expect(page.getByRole('region', { name: 'Last capture' })).toBeVisible()

  // Live is the composer's last button while nothing is typed (Send once something is), and
  // opens the voice home listening at once (report 39 section 3.3).
  await go(page, 'Chat')
  await page.getByLabel('Message').fill('Hello')
  await expect(page.getByRole('button', { name: 'Live', exact: true })).toHaveCount(0)
  await expect(page.getByRole('button', { name: 'Send', exact: true })).toBeVisible()
  await holdSpeech(page, true)
  await openLive(page)
  await expect(page).toHaveURL(/\/live$/)
  const state = page.getByRole('status')
  await expect(state).toHaveText('Listening')
  // The browser's bar is the voice home's night, not the page's day.
  const bar = () =>
    page.evaluate(() => {
      const night = document.querySelector('[data-night]')
      const want = night ? getComputedStyle(night).getPropertyValue('--ps-bg').trim() : ''
      const meta = document.querySelector('meta[name="theme-color"]')?.getAttribute('content')
      return { want, meta }
    })
  await expect.poll(async () => (await bar()).want).not.toBe('')
  const { want, meta } = await bar()
  expect(meta).toBe(want)
  const overflow = () =>
    page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
  expect(await overflow()).toBeLessThanOrEqual(0)

  // 1. A question asked aloud, answered and read out through a voice on the device only.
  await page.getByRole('button', { name: 'Done speaking' }).click()
  await expect(page.getByTestId('voice-transcript')).toHaveText('What should I do first?')
  await expect(page.getByTestId('voice-reply')).toContainText('Start with the first thing')
  await expect(state).toHaveText('Speaking')
  // Said once the server's voice has answered that it has none for this sentence.
  await expect.poll(() => spoken(page)).toContain('Start with the first thing')
  const voices = await page.evaluate(() => (window as unknown as Win).__spoken.map((s) => s.voice))
  expect(new Set(voices)).toEqual(new Set(['Fake English']))

  // Tapping the light while Sakha speaks stops it and listens (barge-in); Escape rests.
  await page.getByRole('button', { name: 'Stop and talk' }).click()
  await expect(state).toHaveText('Listening')
  await page.keyboard.press('Escape')
  await expect(state).toHaveText('Tap to talk')
  await holdSpeech(page, false)

  // 2. A typed request that needs a choice: big numbered cards, read out with numbers.
  await page.getByRole('button', { name: 'Type instead' }).click()
  await page.getByLabel('Type to Sakha').fill('Move my meeting')
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  const choices = page.getByRole('region', { name: /^Question:/ })
  await expect(choices).toBeVisible()
  await expect.poll(() => spoken(page)).toContain('Option 2: The review with Prakash.')

  // Once the choices are read out it listens for the answer, with no tap. A spoken choice lights
  // its card first, then answers it; it is never also a chat message.
  await expect(state).toHaveText('Listening')
  await say(page, 'पहिलो')
  await page.getByRole('button', { name: 'Done speaking' }).click()
  await expect(choices.getByRole('button', { name: /The dentist on Tuesday/ })).toHaveAttribute(
    'aria-pressed',
    'true',
  )
  await expect(page.getByTestId('voice-reply')).toContainText('Done: The dentist on Tuesday.')
  await expect(choices).toHaveCount(0)
  const messages = (await (await page.request.get('/v1/chat')).json()) as { text: string }[]
  expect(messages.map((m) => m.text)).not.toContain('पहिलो')

  // 3. An approval: a spoken yes only lights the hold button; a tap does nothing; a hold does.
  await page.getByLabel('Type to Sakha').fill('Forget what you know about Asha')
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  const approval = page.getByRole('region', { name: 'Approve forget fact' })
  await expect(approval).toBeVisible()
  await expect(state).toHaveText('Tap to talk')
  await page.getByRole('button', { name: 'Talk to Sakha' }).click()
  await say(page, 'हुन्छ')
  await page.getByRole('button', { name: 'Done speaking' }).click()
  const hold = approval.getByRole('button', { name: 'Approve (hold)' })
  await expect(hold).toBeFocused()
  await expect(hold).toHaveClass(/hold-lit/)
  await expect(page.getByTestId('voice-reply')).toHaveText('Hold the button to approve.')
  await hold.click()
  await page.waitForTimeout(800)
  await expect(approval).toBeVisible()
  await hold.hover()
  await page.mouse.down()
  await page.waitForTimeout(800)
  await page.mouse.up()
  await expect(approval).toHaveCount(0)
  await expect(page.getByTestId('voice-reply')).toHaveText('Done.')

  // 4. The end of speech by silence: talk, then quiet, and the clip goes by itself.
  await page.getByRole('button', { name: 'Talk to Sakha' }).click()
  await say(page, 'What should I do first?')
  await level(page, 0.5)
  await page.waitForTimeout(400)
  await level(page, 0)
  await expect(state).not.toHaveText('Listening', { timeout: 4000 })
  await expect(page.getByTestId('voice-transcript')).toHaveText('What should I do first?')

  // Light theme and reduced motion: the home keeps its own look and fits the width.
  await page.emulateMedia({ colorScheme: 'light', reducedMotion: 'reduce' })
  expect(await overflow()).toBeLessThanOrEqual(0)
  if (process.env.PA_SAKHA_SHOTS) {
    await page.screenshot({ path: `${process.env.PA_SAKHA_SHOTS}/${test.info().project.name}.png` })
  }
})

test('a reply is said sentence by sentence while the rest is still written', async ({ page }) => {
  await installFakeVoice(page)
  await newUser(page)
  await openLive(page)
  await page.getByRole('button', { name: 'Type instead' }).click()
  await page.getByLabel('Type to Sakha').fill('Read it aloud (slowly)')
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  await expect(page.getByTestId('voice-reply')).toHaveText(
    'Call Sita first. Then the dentist at eleven; that is all.',
  )
  await expect(page.getByRole('status')).toHaveText('Tap to talk')
  const said = await page.evaluate(() => (window as unknown as Win).__spoken)
  expect(said.map((s) => s.text.trim())).toEqual([
    'Call Sita first.',
    'Then the dentist at eleven; that is all.',
  ])
  // The first sentence was said while only the first piece of the reply was written.
  expect(said[0]?.shown).not.toContain('that is all')
})

test("a spoken turn's stages are sent once it is said, with no words in them", async ({ page }) => {
  await installFakeVoice(page)
  await newUser(page)
  await openLive(page)
  await expect(page.getByRole('status')).toHaveText('Listening')
  await say(page, 'Read it aloud')
  const sent = page.waitForRequest((r) => r.url().endsWith('/v1/voice/timings'))
  await page.getByRole('button', { name: 'Done speaking' }).click()
  const body = (await sent).postDataJSON() as Record<string, unknown>
  expect(Object.keys(body).sort()).toEqual([
    'heard_ms',
    'platform',
    'sounded_ms',
    'total_ms',
    'transport',
    'written_ms',
  ])
  expect(body.platform).toBe('web')
  type Stages = { heard_ms: number; written_ms: number; sounded_ms: number; total_ms: number }
  const { heard_ms, written_ms, sounded_ms, total_ms } = body as Stages
  expect(heard_ms).toBeLessThanOrEqual(written_ms)
  expect(written_ms).toBeLessThanOrEqual(sounded_ms)
  expect(sounded_ms).toBeLessThanOrEqual(total_ms)
})

test('with the live socket on, a spoken turn goes over it and no clip is sent', async ({
  page,
}) => {
  await installFakeVoice(page)
  await page.addInitScript(() => localStorage.setItem('pa-sakha-live', 'on'))
  await newUser(page)
  const posted: string[] = []
  page.on('request', (r) => {
    if (r.method() === 'POST') posted.push(new URL(r.url()).pathname)
  })
  const sockets: WebSocket[] = []
  page.on('websocket', (ws) => sockets.push(ws))
  await openLive(page)
  await expect(page.getByRole('status')).toHaveText('Listening')
  // The fake's one frame carries the words set when listening began (the default ones).
  await level(page, 0) // the person stops: the pause is peeked at, then the utterance ends
  await expect(page.getByTestId('voice-transcript')).toHaveText('What should I do first?')
  await expect(page.getByTestId('voice-reply')).not.toBeEmpty()
  await expect(page.getByRole('status')).toHaveText('Tap to talk')
  // React mounts the page twice in development: the first socket is closed with it.
  const open = sockets.filter((ws) => !ws.isClosed())
  expect(open.map((ws) => new URL(ws.url()).pathname)).toEqual(['/v1/voice/live'])
  expect(posted.filter((p) => p === '/v1/voice/words' || p.startsWith('/v1/chat'))).toEqual([])
})

test('the words are heard at the first pause, and used when nothing follows it', async ({
  page,
}) => {
  await installFakeVoice(page)
  await newUser(page)
  let heard = 0
  page.on('request', (r) => {
    if (r.url().endsWith('/v1/voice/words')) heard += 1
  })
  await openLive(page)
  await expect(page.getByRole('status')).toHaveText('Listening')
  await say(page, 'Read it aloud')
  // The person stops talking: at 0.4 s the clip so far is heard, at 1.2 s the clip ends.
  await level(page, 0)
  await expect(page.getByTestId('voice-reply')).toHaveText(
    'Call Sita first. Then the dentist at eleven; that is all.',
  )
  expect(heard).toBe(1)
})

test('words that sound finished end the wait sooner; words that lead on do not', async ({
  page,
}) => {
  await installFakeVoice(page)
  await newUser(page)
  await openLive(page)
  const state = page.getByRole('status')
  // From the start of the quiet to the end of listening, on the page's own clock.
  const wait = async (words: string) => {
    await expect(state).toHaveText('Listening')
    await say(page, words)
    await level(page, 0.5)
    await page.waitForTimeout(300)
    return page.evaluate(
      () =>
        new Promise<number>((done) => {
          const win = window as unknown as Win
          const quiet = performance.now()
          win.__level = 0
          const status = document.querySelector('[role="status"]')
          const look = () =>
            status?.textContent === 'Listening'
              ? requestAnimationFrame(look)
              : done(performance.now() - quiet)
          look()
        }),
    )
  }
  // The words at 0.4 s lead on, so the whole silence is waited out.
  const leadsOn = await wait('Remind me to call Sita and')
  await expect(state).not.toHaveText('Listening')
  await page.getByRole('button', { name: 'Talk to Sakha' }).click()
  // A question sounds finished: the clip ends once the quiet reaches 0.9 s and the words are back.
  const finished = await wait('Is the dentist on Tuesday?')
  expect(leadsOn).toBeGreaterThanOrEqual(1200)
  expect(finished).toBeLessThan(leadsOn - 200)
})

test("the server's voice says what it can and the device the rest", async ({ page }) => {
  await installFakeVoice(page)
  // A player that keeps what it is given and ends after 30 ms: the fake voice's bytes are not
  // real audio.
  await page.addInitScript(() => {
    const win = window as unknown as { __played: string[] }
    win.__played = []
    class FakeAudio {
      duration = 1
      currentTime = 0
      src: string
      onended: (() => void) | null = null
      onerror: (() => void) | null = null
      constructor(src: string) {
        this.src = src
      }
      async play() {
        const got = await fetch(this.src)
        if (!got.ok) {
          setTimeout(() => this.onerror?.(), 0) // a stream the server could not say, as a browser
          return
        }
        win.__played.push(await got.text())
        this.currentTime = 1
        setTimeout(() => this.onended?.(), 30)
      }
      pause() {}
    }
    window.Audio = FakeAudio as unknown as typeof Audio
  })
  await newUser(page)
  await openLive(page)
  await page.getByRole('button', { name: 'Type instead' }).click()
  await page.getByLabel('Type to Sakha').fill('Say it in your own voice')
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  await expect(page.getByTestId('voice-reply')).toHaveText('Ask Maya first. Then rest.')
  await expect(page.getByRole('status')).toHaveText('Tap to talk')
  const played = await page.evaluate(() => (window as unknown as { __played: string[] }).__played)
  // The sentence waited on is streamed (a WAV head, then the voice as it is made).
  expect(played).toHaveLength(1)
  expect(played[0]).toMatch(/^RIFF[\s\S]*PCM Ask Maya first\.$/)
  // The second sentence the server could not say is said by the device, after the first.
  expect((await spoken(page)).trim()).toBe('Then rest.')
})

test('with the socket on, the sentence waited on is streamed and the rest asked for whole', async ({
  page,
}) => {
  await installFakeVoice(page)
  await page.addInitScript(() => {
    localStorage.setItem('pa-sakha-live', 'on')
    const win = window as unknown as { __played: string[] }
    win.__played = []
    // A stream's WAV says no length: the player reports Infinity, as a browser does.
    class FakeAudio {
      duration = Number.POSITIVE_INFINITY
      currentTime = 0
      src: string
      onended: (() => void) | null = null
      onerror: (() => void) | null = null
      constructor(src: string) {
        this.src = src
      }
      async play() {
        const got = await fetch(this.src)
        if (!got.ok) {
          setTimeout(() => this.onerror?.(), 0) // a refused stream, as a browser's player
          return
        }
        const bytes = new Uint8Array(await got.arrayBuffer())
        win.__played.push(
          `${got.headers.get('content-type')} ${new TextDecoder().decode(bytes.slice(44))}`,
        )
        this.currentTime = 1
        setTimeout(() => this.onended?.(), 30)
      }
      pause() {}
    }
    window.Audio = FakeAudio as unknown as typeof Audio
  })
  const asked: string[] = []
  page.on('request', (r) => {
    if (r.url().includes('/v1/voice/speech'))
      asked.push(`${r.method()} ${new URL(r.url()).pathname}`)
  })
  await newUser(page)
  await openLive(page)
  await page.getByRole('button', { name: 'Type instead' }).click()
  await page.getByLabel('Type to Sakha').fill('Say it in your own voice')
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  await expect(page.getByTestId('voice-reply')).toHaveText('Ask Maya first. Then rest.')
  await expect(page.getByRole('status')).toHaveText('Tap to talk')
  const played = await page.evaluate(() => (window as unknown as { __played: string[] }).__played)
  expect(played).toEqual(['audio/wav PCM Ask Maya first.'])
  // The first sentence was handed over and streamed. "Then rest." was streamed too if the first
  // had ended before it was written, else asked for whole; the fake voice cannot say it either
  // way, so it was asked for once more, whole, and then said by the device.
  expect(asked[0]).toBe('POST /v1/voice/speech/stream')
  expect(asked).toContainEqual(expect.stringMatching(/^GET \/v1\/voice\/speech\/stream\/.+/))
  expect(asked.at(-1)).toBe('POST /v1/voice/speech')
  expect((await spoken(page)).trim()).toBe('Then rest.')
})

test('silence alone is not sent', async ({ page }) => {
  await installFakeVoice(page)
  await newUser(page)
  await level(page, 0)
  await openLive(page)
  await expect(page.getByRole('status')).toHaveText('I did not hear anything. Tap to try again.', {
    timeout: 12_000,
  })
  await expect(page.getByTestId('voice-transcript')).toHaveCount(0)
})

// Opt in with PA_SAKHA_LATENCY=1 and one project: it sets how long the shared fake model thinks.
test('time from the end of speech to the first sound', async ({ page }, info) => {
  test.skip(!process.env.PA_SAKHA_LATENCY, 'a measurement, run on its own')
  const thinks = Number(process.env.PA_SAKHA_LATENCY_THINKS ?? '0.8')
  await page.request.post(`http://127.0.0.1:8011/e2e/rituals/thinks?seconds=${thinks}`)
  await installFakeVoice(page)
  await newUser(page)
  await openLive(page)
  const state = page.getByRole('status')
  const took: number[] = []
  for (let turn = 0; turn < 10; turn += 1) {
    await expect(state).toHaveText('Listening')
    await say(page, 'Read it aloud')
    const before = await page.evaluate(() => (window as unknown as Win).__spoken.length)
    const ended = await page.evaluate(() => performance.now())
    await page.getByRole('button', { name: 'Done speaking' }).click()
    await expect
      .poll(() => page.evaluate(() => (window as unknown as Win).__spoken.length))
      .toBeGreaterThan(before)
    const first = await page.evaluate(
      (i) => (window as unknown as Win).__spoken[i]?.at ?? 0,
      before,
    )
    took.push(Math.round(first - ended))
    await expect(state).toHaveText('Tap to talk')
    await page.getByRole('button', { name: 'Talk to Sakha' }).click()
  }
  await page.request.post('http://127.0.0.1:8011/e2e/rituals/thinks?seconds=0')
  const sorted = [...took].sort((a, b) => a - b)
  info.annotations.push({
    type: 'latency',
    description: `model ${thinks} s; ms ${took.join(' ')}; median ${sorted[5]} p90 ${sorted[8]}`,
  })
  console.log(`latency ${info.project.name}: ${took.join(' ')} median ${sorted[5]}`)
})
