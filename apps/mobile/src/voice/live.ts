import {
  type DeviceFile,
  LiveError,
  type LiveVoice,
  type LiveWords,
  type Schemas,
} from '@pa-sakha/ts-core'
import { wav } from './pcm'

/** One utterance sent over the live voice socket (docs/architecture/live-voice.md). Android
 * gives an app one microphone capture at a time, so no clip is recorded beside the stream:
 * the frames are kept here instead, in memory only, until the words come back, and when the
 * socket cannot be had again they are the clip (`clip`). */
export type Streamed = {
  /** The message id the utterance, and the turn on its words, go under. */
  id: string
  /** About 100 ms of 16 kHz mono 16-bit PCM. */
  frame: (pcm: ArrayBuffer) => void
  /** Speech was heard: what was kept is sent, and each frame from here as it comes. */
  speaking: () => void
  /** At a pause: hear what was said so far while the silence is waited out. */
  peek: () => void
  /** At a pause in a dump: hear the stretch said since the last one, if it is long. */
  pause: () => void
  /** The utterance is over: its words, and with `turn` a chat turn on them at once. */
  end: (turn: boolean) => Promise<LiveWords>
  /** Drops the utterance unheard. */
  cancel: () => void
  /** The kept frames as a WAV clip for the clip routes, once; null when none were kept. */
  clip: () => DeviceFile | null
}

export function streamed(live: LiveVoice, id: string, onEarly: (text: string) => void): Streamed {
  const said = live.begin(id, onEarly)
  let kept: ArrayBuffer[] = []
  return {
    id,
    frame: (pcm) => {
      kept.push(pcm)
      said.frame(pcm)
    },
    speaking: () => said.speaking(),
    peek: () => said.peek(),
    pause: () => said.pause(),
    end: async (turn) => {
      try {
        const words = await said.end(turn)
        kept = [] // heard: the audio is not needed again
        return words
      } catch (e) {
        // Only a socket that could not be had again needs the clip; a refusal is final.
        if (!(e instanceof LiveError && e.status === 0)) kept = []
        throw e
      }
    },
    cancel: () => {
      kept = []
      said.cancel()
    },
    clip: () => {
      if (kept.length === 0) return null
      const bytes = wav(kept)
      kept = []
      // Never written to the phone's storage (ADR 0035): the upload reads these bytes.
      return {
        uri: 'memory:voice.wav',
        name: 'voice.wav',
        type: 'audio/wav',
        bytes: async () => bytes,
      }
    },
  }
}

/** Where a spoken turn's reply comes from: the socket, given the reply written so far each
 * time more of it comes. */
export type Source = {
  id: string
  reply: (show: (written: string) => void) => Promise<Schemas['TurnOut'] | null>
}

/** The reply to the turn on an utterance's words over the socket: the one `end(true)` started
 * (`started`), or one asked for now (words that chose nothing on an open card). Each piece is
 * added to what was shown, and a restart clears it. */
export function replyOver(live: LiveVoice, id: string, words: string, started: boolean): Source {
  return {
    id,
    reply: (show) => {
      let so = ''
      const onText = (add: string) => {
        so += add
        show(so)
      }
      const onRestart = () => {
        so = ''
        show('')
      }
      return started
        ? live.answer(id, words, onText, onRestart)
        : live.say(id, words, onText, onRestart)
    },
  }
}
