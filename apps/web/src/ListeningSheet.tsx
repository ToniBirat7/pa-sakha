import {
  decisionText,
  isSpokenApprovalYes,
  parseSpokenChoice,
  sendVoice,
  spokenTurnText,
  voiceLangForText,
} from '@pa-sakha/ts-core'
import { ApprovalCard, Button, QuestionCard, sends } from '@pa-sakha/ui'
import { type KeyboardEvent, useCallback, useEffect, useRef, useState } from 'react'
import { api, clientId, errorText, must, type Schemas, sendOnce, zone } from './api'

type Card = Schemas['ActionCard']
type Asked = Schemas['QuestionCard']
type Turn = Schemas['TurnOut']

export type SheetState = 'idle' | 'listening' | 'thinking' | 'speaking'

const BAR_SLOTS = ['b0', 'b1', 'b2', 'b3', 'b4', 'b5', 'b6', 'b7'] as const
const BARS = BAR_SLOTS.length
const SILENT_BARS = [12, 12, 12, 12, 12, 12, 12, 12]

export const VOICE_UPDATED = 'pa-sakha:voice-updated'

function notifyUpdated() {
  window.dispatchEvent(new Event(VOICE_UPDATED))
}

function pickRecorderMimeType(): string {
  if (typeof MediaRecorder === 'undefined' || typeof MediaRecorder.isTypeSupported !== 'function') {
    return 'audio/webm'
  }
  for (const kind of [
    'audio/webm;codecs=opus',
    'audio/webm',
    'audio/ogg;codecs=opus',
    'audio/mp4',
  ]) {
    if (MediaRecorder.isTypeSupported(kind)) return kind
  }
  return 'audio/webm'
}

function speakAloud(text: string, onStart: () => void, onDone: () => void): () => void {
  if (typeof window === 'undefined' || !('speechSynthesis' in window) || !text.trim()) {
    onDone()
    return () => {}
  }
  const synth = window.speechSynthesis
  try {
    synth.cancel()
    const utterance = new SpeechSynthesisUtterance(text)
    const targetLang = voiceLangForText(text)
    utterance.lang = targetLang
    const voices = typeof synth.getVoices === 'function' ? synth.getVoices() : []
    if (voices.length > 0) {
      const match =
        voices.find((v) => v.lang.toLowerCase().startsWith(targetLang.slice(0, 2).toLowerCase())) ??
        (targetLang === 'ne-NP'
          ? voices.find((v) => v.lang.toLowerCase().startsWith('hi'))
          : voices.find((v) => v.lang.toLowerCase().startsWith('en')))
      if (match) {
        utterance.voice = match
        utterance.lang = match.lang
      }
    }
    let finished = false
    const finish = () => {
      if (finished) return
      finished = true
      onDone()
    }
    utterance.onstart = () => onStart()
    utterance.onend = finish
    utterance.onerror = finish
    onStart()
    synth.speak(utterance)
    return () => {
      finished = true
      try {
        synth.cancel()
      } catch {
        // Ignore browser speech synthesis cancellation errors.
      }
    }
  } catch {
    onDone()
    return () => {}
  }
}

export function ListeningSheet({ open, onClose }: { open: boolean; onClose: () => void }) {
  const [state, setState] = useState<SheetState>('idle')
  const [bars, setBars] = useState<number[]>(SILENT_BARS)
  const [transcript, setTranscript] = useState('')
  const [reply, setReply] = useState('')
  const [typed, setTyped] = useState('')
  const [error, setError] = useState('')
  const [settled, setSettled] = useState('')
  const [focusApprovalHint, setFocusApprovalHint] = useState(false)
  const [asked, setAsked] = useState<Asked[]>([])
  const [pending, setPending] = useState<Card[]>([])
  const [deciding, setDeciding] = useState('')

  const askedRef = useRef<Asked[]>([])
  const pendingRef = useRef<Card[]>([])
  askedRef.current = asked
  pendingRef.current = pending

  const sheetRef = useRef<HTMLElement>(null)
  const inputRef = useRef<HTMLInputElement>(null)
  const stopAudioRef = useRef<(() => void) | null>(null)
  const recorderRef = useRef<MediaRecorder | null>(null)
  const cancelSpeechRef = useRef<(() => void) | null>(null)
  const discardRecordingRef = useRef(false)

  const stopRecordingHardware = useCallback(() => {
    stopAudioRef.current?.()
    stopAudioRef.current = null
    setBars(SILENT_BARS)
  }, [])

  const stopSpeaking = useCallback(() => {
    cancelSpeechRef.current?.()
    cancelSpeechRef.current = null
    if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
      try {
        window.speechSynthesis.cancel()
      } catch {
        // Ignore browser speech synthesis errors.
      }
    }
  }, [])

  const loadCards = useCallback(async () => {
    try {
      const [cards, questions] = await Promise.all([
        must(api.GET('/v1/approvals')),
        must(api.GET('/v1/questions')),
      ])
      setPending(cards)
      setAsked(questions)
      return { cards, questions }
    } catch {
      return { cards: pendingRef.current, questions: askedRef.current }
    }
  }, [])

  const focusApproveButton = useCallback(() => {
    setFocusApprovalHint(true)
    requestAnimationFrame(() => {
      const buttons = sheetRef.current?.querySelectorAll<HTMLButtonElement>('button')
      if (!buttons) return
      for (const btn of buttons) {
        if (btn.textContent?.trim() === 'Approve') {
          btn.focus()
          break
        }
      }
    })
  }, [])

  const presentTurn = useCallback(
    async (turn: Turn | null | undefined) => {
      const text = turn?.reply ?? ''
      setReply(text)
      const { cards, questions } = await loadCards()
      notifyUpdated()
      const spoken = spokenTurnText(text, questions, cards)
      if (!spoken) {
        setState('idle')
        return
      }
      cancelSpeechRef.current = speakAloud(
        spoken,
        () => setState('speaking'),
        () => setState((now) => (now === 'speaking' ? 'idle' : now)),
      )
    },
    [loadCards],
  )

  const answerQuestion = useCallback(
    async (card: Asked, chosen: string[], other: string | null, skip = false) => {
      stopSpeaking()
      setState('thinking')
      setError('')
      setSettled('')
      setFocusApprovalHint(false)
      try {
        const body = { answers: [{ id: card.id, chosen, other, skip }], timezone: zone }
        const res = await must(api.POST('/v1/questions/answers', { body }))
        await presentTurn(res.turn)
      } catch (e) {
        setError(errorText(e))
        setState('idle')
      }
    },
    [presentTurn, stopSpeaking],
  )

  const decideApproval = useCallback(
    async (card: Card, approve: boolean) => {
      if (deciding) return
      stopSpeaking()
      setDeciding(card.id)
      setError('')
      setSettled('')
      setFocusApprovalHint(false)
      try {
        const params = { path: { approval_id: card.id } }
        const outcome = await must(
          api.POST('/v1/approvals/{approval_id}', { params, body: { approve, timezone: zone } }),
        )
        const statusMsg = decisionText(outcome.status, approve)
        setSettled(statusMsg)
        await loadCards()
        notifyUpdated()
        setState('idle')
      } catch (e) {
        setError(errorText(e))
        setState('idle')
      } finally {
        setDeciding('')
      }
    },
    [deciding, loadCards, stopSpeaking],
  )

  const handleRecognizedWords = useCallback(
    async (words: string, turnFromVoice?: Turn | null) => {
      const activeQuestion = askedRef.current[0]
      if (activeQuestion) {
        const matched = parseSpokenChoice(words, activeQuestion.options)
        if (matched) {
          await answerQuestion(activeQuestion, [matched], null)
          return
        }
      }
      const activeApproval = pendingRef.current[0]
      if (activeApproval && isSpokenApprovalYes(words)) {
        focusApproveButton()
        if (turnFromVoice) {
          await presentTurn(turnFromVoice)
        } else {
          setState('idle')
        }
        return
      }
      if (turnFromVoice) {
        await presentTurn(turnFromVoice)
      }
    },
    [answerQuestion, focusApproveButton, presentTurn],
  )

  const submitBlob = useCallback(
    async (blob: Blob) => {
      setState('thinking')
      setError('')
      setSettled('')
      setFocusApprovalHint(false)
      try {
        const id = clientId()
        const out = await must(sendVoice(api, blob, zone, id))
        setTranscript(out.transcript)
        await handleRecognizedWords(out.transcript, out.turn)
      } catch (e) {
        setError(errorText(e))
        setState('idle')
      }
    },
    [handleRecognizedWords],
  )

  const startListening = useCallback(async () => {
    stopSpeaking()
    stopRecordingHardware()
    setError('')
    setSettled('')
    setFocusApprovalHint(false)
    discardRecordingRef.current = false

    if (typeof navigator === 'undefined' || !navigator.mediaDevices?.getUserMedia) {
      setError('Microphone is not available in this browser. Type below instead.')
      setState('idle')
      return
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      const chunks: BlobPart[] = []
      const mimeType = pickRecorderMimeType()
      const recorder =
        typeof MediaRecorder !== 'undefined'
          ? new MediaRecorder(stream, mimeType ? { mimeType } : undefined)
          : null

      let raf = 0
      let audioCtx: AudioContext | null = null
      const ContextCtor =
        window.AudioContext ??
        (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext
      if (ContextCtor) {
        try {
          audioCtx = new ContextCtor()
          const source = audioCtx.createMediaStreamSource(stream)
          const analyser = audioCtx.createAnalyser()
          analyser.fftSize = 32
          source.connect(analyser)
          const data = new Uint8Array(analyser.frequencyBinCount)
          const tick = () => {
            analyser.getByteFrequencyData(data)
            const next: number[] = []
            for (let i = 0; i < BARS; i += 1) {
              const v = data[i] ?? 0
              next.push(Math.max(12, Math.min(100, Math.round((v / 255) * 100))))
            }
            setBars(next)
            raf = requestAnimationFrame(tick)
          }
          raf = requestAnimationFrame(tick)
        } catch {
          setBars([35, 60, 45, 75, 50, 65, 40, 30])
        }
      } else {
        setBars([35, 60, 45, 75, 50, 65, 40, 30])
      }

      stopAudioRef.current = () => {
        if (raf) cancelAnimationFrame(raf)
        for (const track of stream.getTracks()) {
          track.stop()
        }
        if (audioCtx && audioCtx.state !== 'closed') {
          void audioCtx.close().catch(() => {})
        }
      }

      if (!recorder) {
        stopRecordingHardware()
        setError('Audio recording is not supported in this browser. Type below instead.')
        setState('idle')
        return
      }

      recorderRef.current = recorder
      recorder.ondataavailable = (ev: BlobEvent) => {
        if (ev.data && ev.data.size > 0) chunks.push(ev.data)
      }
      recorder.onstop = () => {
        recorderRef.current = null
        stopRecordingHardware()
        if (discardRecordingRef.current) return
        const blob = new Blob(chunks, { type: recorder.mimeType || mimeType || 'audio/webm' })
        void submitBlob(blob)
      }

      setState('listening')
      recorder.start()
    } catch {
      stopRecordingHardware()
      setError('Microphone permission was denied or no microphone was found. Type below instead.')
      setState('idle')
    }
  }, [stopRecordingHardware, stopSpeaking, submitBlob])

  const finishListening = useCallback(() => {
    const rec = recorderRef.current
    if (rec && rec.state !== 'inactive') {
      discardRecordingRef.current = false
      rec.stop()
    } else {
      stopRecordingHardware()
      setState('idle')
    }
  }, [stopRecordingHardware])

  const closeSheet = useCallback(() => {
    discardRecordingRef.current = true
    const rec = recorderRef.current
    if (rec && rec.state !== 'inactive') {
      try {
        rec.stop()
      } catch {
        // Ignore recorder stop errors when closing.
      }
    }
    recorderRef.current = null
    stopRecordingHardware()
    stopSpeaking()
    setState('idle')
    onClose()
  }, [onClose, stopRecordingHardware, stopSpeaking])

  const sendTyped = async () => {
    const said = typed.trim()
    if (!said || state === 'thinking') return
    if (state === 'listening') {
      discardRecordingRef.current = true
      const rec = recorderRef.current
      if (rec && rec.state !== 'inactive') rec.stop()
      stopRecordingHardware()
    }
    stopSpeaking()
    setTyped('')
    setTranscript(said)
    setError('')
    setSettled('')
    setFocusApprovalHint(false)

    // Check if the user typed a choice to an active question or approval first.
    const activeQuestion = askedRef.current[0]
    if (activeQuestion) {
      const matched = parseSpokenChoice(said, activeQuestion.options)
      if (matched) {
        await answerQuestion(activeQuestion, [matched], null)
        return
      }
    }
    const activeApproval = pendingRef.current[0]
    if (activeApproval && isSpokenApprovalYes(said)) {
      focusApproveButton()
      setState('idle')
      return
    }

    setState('thinking')
    const id = clientId()
    try {
      const turn = await sendOnce(
        (msgId) => must(api.POST('/v1/chat', { body: { text: said, timezone: zone, id: msgId } })),
        800,
        id,
      )
      await presentTurn(turn)
    } catch (e) {
      setError(errorText(e))
      setTyped((now) => now || said)
      setState('idle')
    }
  }

  useEffect(() => {
    if (!open) return
    const onWindowKey = (e: globalThis.KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault()
        closeSheet()
      }
    }
    window.addEventListener('keydown', onWindowKey)
    return () => window.removeEventListener('keydown', onWindowKey)
  }, [open, closeSheet])

  useEffect(() => {
    if (!open) return
    void loadCards()
    void startListening()
    return () => {
      discardRecordingRef.current = true
      const rec = recorderRef.current
      if (rec && rec.state !== 'inactive') {
        try {
          rec.stop()
        } catch {
          // Ignore cleanup errors.
        }
      }
      stopRecordingHardware()
      stopSpeaking()
    }
  }, [open, loadCards, startListening, stopRecordingHardware, stopSpeaking])

  if (!open) return null

  const statusLabel = {
    idle: 'Ready',
    listening: 'Listening',
    thinking: 'Thinking',
    speaking: 'Speaking',
  }[state]

  return (
    <div className="voice-backdrop">
      <section
        ref={sheetRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby="voice-sheet-title"
        className="voice-sheet"
        onKeyDown={(e) => {
          if (e.key === 'Escape') {
            e.preventDefault()
            closeSheet()
          }
        }}
      >
        <div className="voice-sheet-header">
          <div className="voice-sheet-heading">
            <h2 id="voice-sheet-title" className="voice-sheet-title">
              Talk to Sakha
            </h2>
            <span
              className={`ps-badge ps-tone-${state === 'listening' ? 'accent' : 'neutral'}`}
              role="status"
            >
              {statusLabel}
            </span>
          </div>
          <Button variant="ghost" onClick={closeSheet} aria-label="Close voice sheet">
            Close
          </Button>
        </div>

        <div className={`voice-meter voice-meter-${state}`}>
          <meter
            className="app-visually-hidden"
            aria-label="Audio level"
            min={0}
            max={100}
            value={state === 'listening' ? Math.max(...bars) : 0}
          />
          {BAR_SLOTS.map((slot, idx) => (
            <span
              key={slot}
              className="voice-meter-bar"
              style={{
                height: `${state === 'listening' ? (bars[idx] ?? 12) : state === 'speaking' ? 40 : 14}%`,
              }}
            />
          ))}
        </div>

        <div className="voice-controls">
          {state === 'listening' ? (
            <Button onClick={finishListening}>Done speaking</Button>
          ) : (
            <Button onClick={() => void startListening()} disabled={state === 'thinking'}>
              Listen again
            </Button>
          )}
          {state === 'speaking' ? (
            <Button
              variant="secondary"
              onClick={() => {
                stopSpeaking()
                setState('idle')
              }}
            >
              Stop speaking
            </Button>
          ) : null}
        </div>

        {transcript ? (
          <div className="voice-transcript">
            <span className="ps-muted ps-small">You said: </span>
            <span data-testid="voice-transcript">{transcript}</span>
          </div>
        ) : null}

        {reply ? (
          <div className="voice-reply">
            <span className="ps-muted ps-small">Sakha: </span>
            <p
              className="voice-reply-text"
              lang={/[\u0900-\u097F]/.test(reply) ? 'und-Deva' : undefined}
              data-testid="voice-reply"
            >
              {reply}
            </p>
          </div>
        ) : null}

        {focusApprovalHint ? (
          <p role="status" className="ps-muted ps-small">
            Tap Approve to confirm this action.
          </p>
        ) : null}

        {settled ? (
          <p role="status" className="ps-muted">
            {settled}
          </p>
        ) : null}

        {error ? (
          <p role="alert" className="app-error">
            {error}
          </p>
        ) : null}

        {pending.map((card) => (
          <ApprovalCard
            key={card.id}
            tool={card.tool}
            args={card.args}
            provenance={card.provenance}
            names={card.names}
            reason={card.reason}
            tainted={card.tainted}
            busy={deciding !== ''}
            onApprove={() => void decideApproval(card, true)}
            onReject={() => void decideApproval(card, false)}
          />
        ))}

        {asked.map((card) => (
          <QuestionCard
            key={card.id}
            header={card.header}
            question={card.question}
            options={card.options}
            multi={card.multi}
            tainted={card.tainted}
            busy={state === 'thinking'}
            onAnswer={(chosen, other) => void answerQuestion(card, chosen, other)}
            onSkip={() => void answerQuestion(card, [], null, true)}
          />
        ))}

        <div className="ps-capture voice-composer">
          <input
            ref={inputRef}
            type="text"
            aria-label="Type to Sakha"
            className="ps-capture-input"
            placeholder="Or type to Sakha..."
            value={typed}
            onChange={(e) => setTyped(e.target.value)}
            onKeyDown={(e: KeyboardEvent<HTMLInputElement>) => {
              if (sends(e)) {
                e.preventDefault()
                void sendTyped()
              }
            }}
          />
          <Button onClick={() => void sendTyped()} disabled={state === 'thinking' || !typed.trim()}>
            Send
          </Button>
        </div>
      </section>
    </div>
  )
}
