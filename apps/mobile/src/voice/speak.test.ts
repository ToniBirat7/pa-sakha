import type { CloudSaid } from '@pa-sakha/ts-core'
import * as ExpoAudio from 'expo-audio'
import * as Speech from 'expo-speech'
import { bytesOf, type Cloud, openVoice, speak, streamsPlayAgain } from './speak'

describe('mobile openVoice with cloudSpeech (A34)', () => {
  beforeEach(() => {
    jest.clearAllMocks()
  })

  test('sentences play in order while later ones are still being fetched', async () => {
    const words: number[] = []
    let ended = false

    const audioBlob1 = {
      size: 1024,
      type: 'audio/mpeg',
      arrayBuffer: async () => new ArrayBuffer(1024),
    } as unknown as Blob
    const audioBlob2 = {
      size: 2048,
      arrayBuffer: async () => new ArrayBuffer(2048),
    } as unknown as Blob

    let resolveSentence2Audio: (val: CloudSaid) => void = () => {}
    const sentence2Promise = new Promise<CloudSaid>((resolve) => {
      resolveSentence2Audio = resolve
    })

    const calls: string[] = []
    const cloud: Cloud = jest.fn(async (text: string) => {
      calls.push(text)
      if (text === 'First sentence.') {
        return { audio: audioBlob1, off: false }
      }
      return sentence2Promise
    })

    const voice = openVoice(
      (at) => words.push(at),
      () => {
        ended = true
      },
      () => {},
      cloud,
    )

    // Add first sentence and second sentence
    voice.add({ text: 'First sentence.', at: 0 })
    voice.add({ text: 'Second sentence.', at: 16 })
    voice.close()

    // Both should have been requested immediately in parallel
    expect(calls).toEqual(['First sentence.', 'Second sentence.'])

    // Wait for first sentence player to start
    await new Promise((resolve) => setTimeout(resolve, 25))
    expect(ExpoAudio.createAudioPlayer).toHaveBeenCalledTimes(1)
    expect(ExpoAudio.createAudioPlayer).toHaveBeenLastCalledWith(
      expect.stringMatching(/^file:\/\/\/cache\/speech_.*\.mp3$/),
    )

    // Resolve second sentence while first is playing or finished
    resolveSentence2Audio?.({ audio: audioBlob2, off: false })

    // Wait for second sentence to play and finish
    await new Promise((resolve) => setTimeout(resolve, 50))
    expect(ExpoAudio.createAudioPlayer).toHaveBeenCalledTimes(2)
    expect(ended).toBe(true)
  })

  test('the sentence the person waits on is streamed with the sign-in, later ones asked whole', async () => {
    const blob = { size: 512, type: 'audio/mpeg', arrayBuffer: async () => new ArrayBuffer(512) }
    const waits: (boolean | undefined)[] = []
    const cloud: Cloud = jest.fn(async (_text: string, _signal: AbortSignal, waiting?: boolean) => {
      waits.push(waiting)
      return waiting
        ? {
            audio: null,
            off: false,
            url: 'https://api.test/v1/voice/speech/stream/t1',
            headers: { Authorization: 'Bearer a1' },
          }
        : { audio: blob as unknown as Blob, off: false }
    })
    let ended = false
    const voice = openVoice(
      () => {},
      () => {
        ended = true
      },
      () => {},
      cloud,
    )
    voice.add({ text: 'First sentence.', at: 0 })
    voice.add({ text: 'Second sentence.', at: 16 })
    voice.close()
    expect(waits).toEqual([true, false])
    await new Promise((resolve) => setTimeout(resolve, 60))
    expect(ExpoAudio.createAudioPlayer).toHaveBeenNthCalledWith(1, {
      uri: 'https://api.test/v1/voice/speech/stream/t1',
      headers: { Authorization: 'Bearer a1' },
    })
    expect(ExpoAudio.createAudioPlayer).toHaveBeenNthCalledWith(
      2,
      expect.stringMatching(/^file:\/\/\/cache\/speech_.*\.mp3$/),
    )
    expect(ended).toBe(true)
  })

  test('a reply stopped before its turn closes it does not end again', () => {
    const ended = jest.fn()
    const voice = openVoice(
      () => {},
      ended,
      () => {},
    )
    voice.stop()
    voice.close()
    expect(ended).not.toHaveBeenCalled()
  })

  test('a stream the player cannot open is asked for once more, whole, and not streamed again', async () => {
    const blob = { size: 512, type: 'audio/mpeg', arrayBuffer: async () => new ArrayBuffer(512) }
    const make = jest.mocked(ExpoAudio.createAudioPlayer)
    const usual = make.getMockImplementation()
    // The stream's player says it failed (a refused or expired sign-in), as Media3 does.
    make.mockImplementationOnce((source) => {
      const player = usual?.(source) as unknown as {
        play: () => void
        addListener: (event: string, cb: (status: unknown) => void) => void
      }
      let hear: (status: unknown) => void = () => {}
      player.addListener = (_event, cb) => {
        hear = cb
      }
      player.play = () => setTimeout(() => hear({ error: 'Response code: 401' }), 5)
      return player as never
    })
    const waits: (boolean | undefined)[] = []
    const cloud: Cloud = jest.fn(async (_text: string, _signal: AbortSignal, waiting?: boolean) => {
      waits.push(waiting)
      return waiting
        ? { audio: null, off: false, url: 'https://api.test/v1/voice/speech/stream/t1' }
        : { audio: blob as unknown as Blob, off: false }
    })
    let ended = false
    const voice = openVoice(
      () => {},
      () => {
        ended = true
      },
      () => {},
      cloud,
    )
    voice.add({ text: 'Only sentence.', at: 0 })
    voice.close()
    await new Promise((resolve) => setTimeout(resolve, 80))
    expect(waits).toEqual([true, false])
    expect(ExpoAudio.createAudioPlayer).toHaveBeenCalledTimes(2)
    expect(Speech.speak).not.toHaveBeenCalled()
    expect(ended).toBe(true)

    // A stream did not play: for a while the next reply is asked for whole from its first sentence.
    const later: (boolean | undefined)[] = []
    const again = openVoice(
      () => {},
      () => {},
      () => {},
      jest.fn(async (_text: string, _signal: AbortSignal, waiting?: boolean) => {
        later.push(waiting)
        return { audio: blob as unknown as Blob, off: false }
      }),
    )
    again.add({ text: 'Next reply.', at: 0 })
    again.close()
    await new Promise((resolve) => setTimeout(resolve, 50))
    expect(later).toEqual([false])
    streamsPlayAgain()
  })

  test('a sentence the server could not say goes to the device at once, not after a second ask', async () => {
    const blob = { size: 512, type: 'audio/mpeg', arrayBuffer: async () => new ArrayBuffer(512) }
    const answers: CloudSaid[] = [
      { audio: blob as unknown as Blob, off: false },
      { audio: null, off: false },
    ]
    const cloud: Cloud = jest.fn(async () => answers.shift() ?? { audio: null, off: false })
    jest.mocked(Speech.speak).mockImplementationOnce((_text, options) => {
      options?.onStart?.()
      setTimeout(() => options?.onDone?.(), 5)
    })
    let ended = false
    const voice = openVoice(
      () => {},
      () => {
        ended = true
      },
      () => {},
      cloud,
    )
    voice.add({ text: 'First sentence.', at: 0 })
    voice.add({ text: 'Second sentence.', at: 16 })
    voice.close()
    await new Promise((resolve) => setTimeout(resolve, 60))
    expect(cloud).toHaveBeenCalledTimes(2)
    expect(ExpoAudio.createAudioPlayer).toHaveBeenCalledTimes(1)
    expect(Speech.speak).toHaveBeenCalledWith('Second sentence.', expect.anything())
    expect(ended).toBe(true)
  })

  test('the sentences after the first are asked for together, in pieces of one script', async () => {
    const blob = { size: 512, type: 'audio/mpeg', arrayBuffer: async () => new ArrayBuffer(512) }
    const calls: string[] = []
    const cloud: Cloud = jest.fn(async (text: string) => {
      calls.push(text)
      return { audio: blob as unknown as Blob, off: false }
    })
    const words: number[] = []
    let ended = false
    const voice = openVoice(
      (at) => words.push(at),
      () => {
        ended = true
      },
      () => {},
      cloud,
    )
    voice.add({ text: 'First sentence.', at: 0 })
    voice.add({ text: 'Second one.', at: 16 })
    voice.add({ text: 'Third one here.', at: 28 })
    voice.add({ text: 'भोलि बिहान।', at: 44 })
    expect(calls).toEqual(['First sentence.']) // the rest waits for the reply to be complete
    voice.close()
    expect(calls).toEqual(['First sentence.', 'Second one. Third one here.', 'भोलि बिहान।'])
    await new Promise((resolve) => setTimeout(resolve, 80))
    expect(ExpoAudio.createAudioPlayer).toHaveBeenCalledTimes(3)
    // Words of a piece are placed in the whole reply, not in the piece's own text.
    expect(words).toEqual(expect.arrayContaining([16, 28]))
    expect(words.every((at) => at < 44 + 'भोलि बिहान।'.length)).toBe(true)
    expect(ended).toBe(true)
  })

  test('a missing audio falls to the device voice', async () => {
    let ended = false
    const cloud: Cloud = jest.fn(async () => {
      return { audio: null, off: false }
    })

    // Mock Speech.speak to trigger onDone so queue advances
    jest.mocked(Speech.speak).mockImplementationOnce((_text, options) => {
      options?.onStart?.()
      setTimeout(() => options?.onDone?.(), 10)
    })

    const voice = openVoice(
      () => {},
      () => {
        ended = true
      },
      () => {},
      cloud,
    )

    voice.add({ text: 'Hello device fallback.', at: 0 })
    voice.close()

    await new Promise((resolve) => setTimeout(resolve, 30))

    expect(cloud).toHaveBeenCalledTimes(1)
    expect(Speech.speak).toHaveBeenCalledWith(
      'Hello device fallback.',
      expect.objectContaining({
        language: expect.any(String),
      }),
    )
    expect(ended).toBe(true)
  })

  test('off: true stops further requests to cloud', async () => {
    let ended = false
    const calls: string[] = []
    const cloud: Cloud = jest.fn(async (text: string) => {
      calls.push(text)
      // First sentence hits rate limit or voice unavailable
      return { audio: null, off: true }
    })

    // Mock Speech.speak to trigger onDone
    jest.mocked(Speech.speak).mockImplementation((_text, options) => {
      options?.onStart?.()
      setTimeout(() => options?.onDone?.(), 10)
    })

    const voice = openVoice(
      () => {},
      () => {
        ended = true
      },
      () => {},
      cloud,
    )

    voice.add({ text: 'Sentence one.', at: 0 })

    await new Promise((resolve) => setTimeout(resolve, 25))

    // First sentence returned off: true
    expect(calls).toEqual(['Sentence one.'])

    // Add second sentence after off: true took effect
    voice.add({ text: 'Sentence two.', at: 14 })
    voice.close()

    await new Promise((resolve) => setTimeout(resolve, 30))

    // Second sentence should NOT have called cloud, but spoken via device
    expect(calls).toEqual(['Sentence one.'])
    expect(Speech.speak).toHaveBeenCalledWith(
      'Sentence two.',
      expect.objectContaining({
        language: expect.any(String),
      }),
    )
    expect(ended).toBe(true)
  })

  test("a blob with no arrayBuffer, as React Native's, is read through FileReader", async () => {
    const read: unknown[] = []
    class NativeReader {
      result: ArrayBuffer | null = null
      error = null
      onloadend: (() => void) | null = null
      readAsArrayBuffer(blob: unknown) {
        read.push(blob)
        this.result = new ArrayBuffer(8)
        setTimeout(() => this.onloadend?.(), 0)
      }
    }
    const saved = globalThis.FileReader
    globalThis.FileReader = NativeReader as unknown as typeof FileReader
    try {
      const nativeBlob = { size: 8 } as unknown as Blob
      await expect(bytesOf(nativeBlob)).resolves.toBeInstanceOf(ArrayBuffer)
      expect(read).toEqual([nativeBlob])

      const voice = openVoice(
        () => {},
        () => {},
        () => {},
        async () => ({ audio: nativeBlob, off: false }),
      )
      voice.add({ text: 'Said in Sakha voice.', at: 0 })
      await new Promise((resolve) => setTimeout(resolve, 25))
      expect(ExpoAudio.createAudioPlayer).toHaveBeenCalledTimes(1)
      expect(Speech.speak).not.toHaveBeenCalled()
      voice.stop()
    } finally {
      globalThis.FileReader = saved
    }
  })

  test('speak helper queues sentences and closes', async () => {
    let ended = false
    const cloud: Cloud = jest.fn(async () => ({
      audio: null,
      off: false,
    }))

    jest.mocked(Speech.speak).mockImplementation((_text, options) => {
      options?.onStart?.()
      setTimeout(() => options?.onDone?.(), 10)
    })

    const speaking = speak(
      'One. Two.',
      () => {},
      () => {
        ended = true
      },
      cloud,
    )

    expect(speaking).not.toBeNull()
    await new Promise((resolve) => setTimeout(resolve, 40))
    expect(ended).toBe(true)
  })
})
