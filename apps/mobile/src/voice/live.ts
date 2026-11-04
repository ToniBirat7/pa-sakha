import {
  type DeviceFile,
  LiveError,
  type LiveVoice,
  type LiveWords,
  type Schemas,
} from '@pa-sakha/ts-core'
import { peakDb, wav } from './pcm'

/** One utterance sent over the live voice socket (docs/architecture/live-voice.md). Android
 * gives an app one microphone capture at a time, so no clip is recorded beside the stream:
 * the frames are kept here instead, in memory only, until the words come back, and when the
 * socket cannot be had again they are the clips (`clips`). */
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
  /** The kept frames as WAV clips for the clip routes, once: one, or for a dump longer than a
   * clip may be, several in order (`pieces`); none when none were kept. */
  clips: () => DeviceFile[]
}

/** Frames in one clip at most: 50 s, under the clip routes' 2 MB. */
export const PIECE_FRAMES = 500
/** A long dump is cut at its quietest frame among the last this many of each piece (10 s). */
const CUT_WITHIN = 100

/** `frames` in pieces of at most `PIECE_FRAMES`, each but the last cut at its quietest frame
 * near the end (the latest of equals), so a word is seldom split between two clips. */
export function pieces(frames: readonly ArrayBuffer[]): ArrayBuffer[][] {
  const out: ArrayBuffer[][] = []
  let start = 0
  while (frames.length - start > PIECE_FRAMES) {
    let cut = start + PIECE_FRAMES
    let quietest = Number.POSITIVE_INFINITY
    for (let n = start + PIECE_FRAMES - CUT_WITHIN; n < start + PIECE_FRAMES; n++) {
      const db = peakDb(frames[n] as ArrayBuffer)
      if (db <= quietest) {
        quietest = db
        cut = n + 1
      }
    }
    out.push(frames.slice(start, cut))
    start = cut
  }
  if (start < frames.length) out.push(frames.slice(start))
  return out
}

/** The words of `clips` one after another, each heard alone. */
export async function wordsOf(
  clips: readonly DeviceFile[],
  hear: (file: DeviceFile) => Promise<{ transcript: string }>,
): Promise<string> {
  const said: string[] = []
  for (const clip of clips) said.push((await hear(clip)).transcript.trim())
  return said.filter(Boolean).join(' ')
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
    clips: () => {
      const all = pieces(kept)
      kept = []
      // Never written to the phone's storage (ADR 0035): the upload reads these bytes.
      return all.map((piece) => {
        const bytes = wav(piece)
        return {
          uri: 'memory:voice.wav',
          name: 'voice.wav',
          type: 'audio/wav',
          bytes: async () => bytes,
        }
      })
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
