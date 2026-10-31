// One recording: the microphone, a level for the light, and the end of speech found by
// silence. The level never goes through React state: it is written to a CSS variable, so the
// page does not render sixty times a second.

/** Silence this long after speech ends the clip, as assistants do (A17, report 35). */
export const SILENCE_MS = 1200
/** No speech this long after the start: nothing is sent (a clip of silence costs a call). */
export const NO_SPEECH_MS = 8000
/** The server takes 60 seconds; stop a little before. */
export const LONGEST_MS = 55_000

export type Clip = { blob: Blob; heardSpeech: boolean }

export type Recording = {
  /** Ends the clip and sends it to `onClip`. */
  finish: () => void
  /** Ends the clip and drops it. */
  cancel: () => void
}

function recorderType(): string {
  if (typeof MediaRecorder.isTypeSupported !== 'function') return ''
  for (const kind of ['audio/webm;codecs=opus', 'audio/webm', 'audio/ogg;codecs=opus', 'audio/mp4'])
    if (MediaRecorder.isTypeSupported(kind)) return kind
  return ''
}

/** Starts the microphone. `level` gets 0 to 1 about sixty times a second; `onClip` gets the
 * clip when it ends by `finish`, by silence after speech, or at the longest length. Throws when
 * the microphone cannot be had (denied, missing, or no MediaRecorder). */
export async function record(
  level: (value: number) => void,
  onClip: (clip: Clip) => void,
): Promise<Recording> {
  if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === 'undefined')
    throw new Error('no microphone')
  const stream = await navigator.mediaDevices.getUserMedia({
    audio: { echoCancellation: true, noiseSuppression: true, channelCount: 1 },
  })
  const type = recorderType()
  const recorder = new MediaRecorder(stream, type ? { mimeType: type } : undefined)
  const chunks: Blob[] = []
  let dropped = false
  let heardSpeech = false
  let raf = 0
  let context: AudioContext | null = null

  const release = () => {
    cancelAnimationFrame(raf)
    for (const track of stream.getTracks()) track.stop()
    if (context && context.state !== 'closed') void context.close().catch(() => {})
    level(0)
  }

  recorder.ondataavailable = (event) => {
    if (event.data.size > 0) chunks.push(event.data)
  }
  recorder.onstop = () => {
    release()
    if (dropped) return
    onClip({
      blob: new Blob(chunks, { type: recorder.mimeType || type || 'audio/webm' }),
      heardSpeech,
    })
  }
  const end = (drop: boolean) => {
    dropped = drop
    if (recorder.state !== 'inactive') recorder.stop()
    else release()
  }

  try {
    context = new AudioContext()
    const analyser = context.createAnalyser()
    analyser.fftSize = 512
    context.createMediaStreamSource(stream).connect(analyser)
    const samples = new Uint8Array(analyser.fftSize)
    const started = performance.now()
    let floor = 0.02
    let quietSince = 0
    const tick = () => {
      const now = performance.now()
      let rms: number
      if (typeof analyser.getByteTimeDomainData === 'function') {
        analyser.getByteTimeDomainData(samples)
        let sum = 0
        for (const s of samples) sum += ((s - 128) / 128) ** 2
        rms = Math.sqrt(sum / samples.length)
      } else {
        analyser.getByteFrequencyData(samples)
        rms = samples.reduce((a, b) => a + b, 0) / samples.length / 255
      }
      const speaking = rms > Math.max(0.035, floor * 2.5)
      // The room's own noise, learnt while quiet (and in the first moments, unless loud).
      if (!speaking || (now - started < 300 && rms < 0.15)) floor = floor * 0.95 + rms * 0.05
      level(Math.min(1, rms * 6))
      if (speaking) {
        heardSpeech = true
        quietSince = 0
      } else if (heardSpeech) {
        quietSince ||= now
        if (now - quietSince > SILENCE_MS) return end(false)
      } else if (now - started > NO_SPEECH_MS) {
        return end(false)
      }
      if (now - started > LONGEST_MS) return end(false)
      raf = requestAnimationFrame(tick)
    }
    raf = requestAnimationFrame(tick)
  } catch {
    // No level and no end of speech in this browser: the person ends the clip with a tap.
    heardSpeech = true
  }

  recorder.start()
  return { finish: () => end(false), cancel: () => end(true) }
}

/** Whether the microphone is already allowed, so the home may listen without asking. */
export async function microphoneAllowed(): Promise<boolean> {
  try {
    const status = await navigator.permissions.query({ name: 'microphone' as PermissionName })
    return status.state === 'granted'
  } catch {
    return false
  }
}
