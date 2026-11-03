import { FRAME_SAMPLES, framer, peakDb, RATE, wav } from './pcm'

/** 16-bit little-endian PCM of these samples, interleaved as given. */
function pcm(samples: number[]): ArrayBuffer {
  const view = new DataView(new ArrayBuffer(samples.length * 2))
  samples.forEach((s, i) => {
    view.setInt16(i * 2, s, true)
  })
  return view.buffer
}

function samplesOf(frame: ArrayBuffer): number[] {
  const view = new DataView(frame)
  return Array.from({ length: frame.byteLength / 2 }, (_, i) => view.getInt16(i * 2, true))
}

const ramp = (n: number, from = 0) =>
  Array.from({ length: n }, (_, i) => ((from + i) % 2000) - 1000)

describe('framer', () => {
  it('passes 16 kHz mono through unchanged, in 100 ms frames of 3,200 bytes', () => {
    const frames: ArrayBuffer[] = []
    const take = framer((f) => frames.push(f))
    const said = ramp(2 * FRAME_SAMPLES + 1)
    // Split across buffers at an odd place: no sample is lost or doubled at the seams.
    take({ data: pcm(said.slice(0, 1000)), sampleRate: RATE, channels: 1 })
    take({ data: pcm(said.slice(1000)), sampleRate: RATE, channels: 1 })
    expect(frames.map((f) => f.byteLength)).toEqual([3200, 3200])
    expect(frames.flatMap(samplesOf)).toEqual(said.slice(0, 2 * FRAME_SAMPLES))
  })

  it('resamples 48 kHz to 16 kHz at the rate each buffer gives, and averages two channels', () => {
    const frames: ArrayBuffer[] = []
    const take = framer((f) => frames.push(f))
    const said = ramp(3 * 2 * FRAME_SAMPLES + 3)
    // Stereo: the right channel is the left one plus 10, so their average is the left plus 5.
    const stereo = said.flatMap((s) => [s, s + 10])
    take({ data: pcm(stereo.slice(0, 4801 * 2)), sampleRate: 48_000, channels: 2 })
    take({ data: pcm(stereo.slice(4801 * 2)), sampleRate: 48_000, channels: 2 })
    expect(frames.map((f) => f.byteLength)).toEqual([3200, 3200])
    const out = frames.flatMap(samplesOf)
    expect(out).toEqual(Array.from({ length: 2 * FRAME_SAMPLES }, (_, k) => (said[3 * k] ?? 0) + 5))
  })

  it('interpolates between samples when the rate is not a multiple', () => {
    const frames: ArrayBuffer[] = []
    const take = framer((f) => frames.push(f))
    // 24 kHz: every other output sample falls halfway between two inputs.
    take({
      data: pcm(Array.from({ length: 2401 }, (_, i) => i * 4)),
      sampleRate: 24_000,
      channels: 1,
    })
    expect(samplesOf(frames[0] as ArrayBuffer).slice(0, 5)).toEqual([0, 6, 12, 18, 24])
  })

  it('keeps a frame not yet full for the next buffer, and ignores an empty one', () => {
    const frames: ArrayBuffer[] = []
    const take = framer((f) => frames.push(f))
    take({ data: pcm(ramp(FRAME_SAMPLES)), sampleRate: RATE, channels: 1 })
    take({ data: new ArrayBuffer(0), sampleRate: RATE, channels: 1 })
    expect(frames).toHaveLength(0)
    take({ data: pcm([5]), sampleRate: RATE, channels: 1 })
    expect(frames).toHaveLength(1)
  })
})

describe('peakDb', () => {
  it('meters the loudest sample in dBFS, and silence as -160', () => {
    expect(peakDb(pcm([0, 0, 0]))).toBe(-160)
    expect(peakDb(pcm([100, -32768, 5]))).toBeCloseTo(0)
    expect(peakDb(pcm([0, 3277]))).toBeCloseTo(-20, 1)
  })
})

describe('wav', () => {
  it('wraps 16 kHz mono 16-bit frames as one WAV file with the same audio', () => {
    const a = pcm(ramp(FRAME_SAMPLES))
    const b = pcm(ramp(FRAME_SAMPLES, 7))
    const file = wav([a, b])
    const head = new DataView(file.buffer)
    const text = (at: number) => String.fromCharCode(...file.slice(at, at + 4))
    expect([text(0), text(8), text(12), text(36)]).toEqual(['RIFF', 'WAVE', 'fmt ', 'data'])
    expect(head.getUint32(4, true)).toBe(36 + 6400)
    expect(head.getUint16(20, true)).toBe(1) // PCM
    expect(head.getUint16(22, true)).toBe(1) // mono
    expect(head.getUint32(24, true)).toBe(16_000)
    expect(head.getUint32(28, true)).toBe(32_000)
    expect(head.getUint16(32, true)).toBe(2)
    expect(head.getUint16(34, true)).toBe(16)
    expect(head.getUint32(40, true)).toBe(6400)
    expect(file.byteLength).toBe(44 + 6400)
    expect([...file.slice(44)]).toEqual([...new Uint8Array(a), ...new Uint8Array(b)])
  })
})
