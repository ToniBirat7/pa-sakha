// The microphone as 16 kHz mono 16-bit PCM in 100 ms frames, for the live voice socket
// (docs/architecture/live-voice.md). Runs on the audio thread; each frame is posted to the page.
const RATE = 16000
const FRAME = 1600 // 100 ms

class Pcm16k extends AudioWorkletProcessor {
  constructor() {
    super()
    this.step = sampleRate / RATE
    this.at = 0
    this.last = 0
    this.out = new Int16Array(FRAME)
    this.n = 0
  }

  process(inputs) {
    const input = inputs[0]?.[0]
    if (!input) return true
    let at = this.at
    while (at < input.length) {
      const i = Math.floor(at)
      const a = i < 0 ? this.last : input[i]
      const b = i + 1 < input.length ? input[i + 1] : a
      const s = Math.max(-1, Math.min(1, a + (b - a) * (at - i)))
      this.out[this.n] = s < 0 ? s * 0x8000 : s * 0x7fff
      this.n += 1
      if (this.n === FRAME) {
        this.port.postMessage(this.out.buffer, [this.out.buffer])
        this.out = new Int16Array(FRAME)
        this.n = 0
      }
      at += this.step
    }
    this.at = at - input.length
    this.last = input[input.length - 1]
    return true
  }
}

registerProcessor('pcm-16k', Pcm16k)
