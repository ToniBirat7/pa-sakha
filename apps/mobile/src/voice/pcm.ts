// The microphone as the live voice socket takes it (docs/architecture/live-voice.md): 16 kHz
// mono 16-bit little-endian PCM in 100 ms frames, made from whatever rate and channels the
// phone's stream gives, by the same linear resampling as the web's pcm-worklet.js.

export const RATE = 16_000
/** 100 ms at `RATE`. */
export const FRAME_SAMPLES = 1_600

/** One buffer of 16-bit little-endian PCM, interleaved, as `expo-audio`'s AudioStream gives it. */
export type Pcm16 = { data: ArrayBuffer; sampleRate: number; channels: number }

/** Takes buffers at any rate and gives `onFrame` 100 ms frames of 16 kHz mono PCM. Each
 * buffer's own rate is used, since the phone may not give the one asked for; channels are
 * averaged. A frame not yet full when the stream stops is dropped, as the web's is. */
export function framer(onFrame: (pcm: ArrayBuffer) => void): (buffer: Pcm16) => void {
  let frame = new DataView(new ArrayBuffer(FRAME_SAMPLES * 2))
  let filled = 0
  // Where the next output sample falls, in input samples from the start of the next buffer:
  // from -1, between the last buffer's last sample and this one's first.
  let at = 0
  let last = 0
  return ({ data, sampleRate, channels }) => {
    const view = new DataView(data)
    const width = Math.max(1, channels)
    const n = Math.floor(data.byteLength / (2 * width))
    if (n === 0 || !(sampleRate > 0)) return
    const sample = (i: number): number => {
      if (i < 0) return last
      let sum = 0
      for (let c = 0; c < width; c += 1) sum += view.getInt16((i * width + c) * 2, true)
      return sum / width
    }
    const step = sampleRate / RATE
    while (at < n - 1) {
      const i = Math.floor(at)
      const a = sample(i)
      const value = Math.round(a + (sample(i + 1) - a) * (at - i))
      frame.setInt16(filled * 2, Math.max(-32768, Math.min(32767, value)), true)
      filled += 1
      if (filled === FRAME_SAMPLES) {
        onFrame(frame.buffer)
        frame = new DataView(new ArrayBuffer(FRAME_SAMPLES * 2))
        filled = 0
      }
      at += step
    }
    at -= n
    last = sample(n - 1)
  }
}

/** The loudest sample of a buffer in dBFS, as Android's recorder meters a clip; -160 for none. */
export function peakDb(data: ArrayBuffer): number {
  const view = new DataView(data)
  let peak = 0
  for (let i = 0; i + 1 < data.byteLength; i += 2) {
    const value = Math.abs(view.getInt16(i, true))
    if (value > peak) peak = value
  }
  return peak === 0 ? -160 : 20 * Math.log10(peak / 32768)
}

/** Frames of 16 kHz mono 16-bit PCM as one WAV file, which the clip routes take. */
export function wav(frames: readonly ArrayBuffer[]): Uint8Array<ArrayBuffer> {
  const size = frames.reduce((sum, f) => sum + f.byteLength, 0)
  const out = new Uint8Array(44 + size)
  const head = new DataView(out.buffer)
  const tag = (at: number, text: string) => {
    for (let i = 0; i < 4; i += 1) head.setUint8(at + i, text.charCodeAt(i))
  }
  tag(0, 'RIFF')
  head.setUint32(4, 36 + size, true)
  tag(8, 'WAVE')
  tag(12, 'fmt ')
  head.setUint32(16, 16, true) // the format chunk's size
  head.setUint16(20, 1, true) // PCM
  head.setUint16(22, 1, true) // mono
  head.setUint32(24, RATE, true)
  head.setUint32(28, RATE * 2, true) // bytes a second
  head.setUint16(32, 2, true) // bytes a sample
  head.setUint16(34, 16, true) // bits a sample
  tag(36, 'data')
  head.setUint32(40, size, true)
  let at = 44
  for (const f of frames) {
    out.set(new Uint8Array(f), at)
    at += f.byteLength
  }
  return out
}
