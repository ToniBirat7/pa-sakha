import {
  clientId,
  type DeviceFile,
  decisionText,
  isSpokenApprovalYes,
  parseSpokenChoice,
  type Schemas,
  spokenTurnText,
  voiceLangForText,
} from '@pa-sakha/ts-core'
import {
  AudioModule,
  RecordingPresets,
  requestRecordingPermissionsAsync,
  setAudioModeAsync,
} from 'expo-audio'
import * as Speech from 'expo-speech'
import { useCallback, useEffect, useRef, useState } from 'react'
import { Modal, ScrollView, Text, TextInput, View } from 'react-native'
import { ApprovalCard, Button, QuestionCard } from './components'
import type { Session } from './session'
import { useTheme } from './theme'

export type VoiceSession = Pick<
  Session,
  'say' | 'approvals' | 'decide' | 'questions' | 'answer'
> & {
  voice?: (file: DeviceFile, id?: string) => Promise<Schemas['VoiceOut']>
  words?: (file: DeviceFile) => Promise<Schemas['WordsOut']>
}

export type SheetState = 'idle' | 'listening' | 'thinking' | 'speaking'

const BAR_SLOTS = ['b0', 'b1', 'b2', 'b3', 'b4', 'b5', 'b6', 'b7'] as const
const SILENT_BARS = [12, 12, 12, 12, 12, 12, 12, 12]

type RecorderHandle = {
  prepareToRecordAsync: () => Promise<void>
  record: () => void
  stop: () => Promise<void>
  getStatus: () => { isRecording: boolean; metering?: number; url: string | null }
  uri: string | null
}

function createRecorder(): RecorderHandle {
  const Ctor = AudioModule.AudioRecorder
  return new Ctor({
    ...RecordingPresets.HIGH_QUALITY,
    isMeteringEnabled: true,
  }) as unknown as RecorderHandle
}

function dBToBars(metering: number | undefined): number[] {
  if (metering === undefined || Number.isNaN(metering)) {
    return [35, 55, 45, 70, 50, 60, 40, 30]
  }
  const normalized = Math.max(12, Math.min(100, Math.round(((metering + 60) / 60) * 100)))
  return BAR_SLOTS.map((_, idx) =>
    Math.max(12, Math.min(100, Math.round(normalized * (0.65 + (idx % 3) * 0.15)))),
  )
}

export function ListeningSheet({
  open,
  onClose,
  session,
  onUpdated,
}: {
  open: boolean
  onClose: () => void
  session: VoiceSession
  onUpdated?: () => void
}) {
  const { color, font, radius, space } = useTheme()
  const [state, setState] = useState<SheetState>('idle')
  const [bars, setBars] = useState<number[]>(SILENT_BARS)
  const [transcript, setTranscript] = useState('')
  const [reply, setReply] = useState('')
  const [typed, setTyped] = useState('')
  const [error, setError] = useState('')
  const [settled, setSettled] = useState('')
  const [focusApprovalHint, setFocusApprovalHint] = useState(false)
  const [asked, setAsked] = useState<Schemas['QuestionCard'][]>([])
  const [pending, setPending] = useState<Schemas['ActionCard'][]>([])
  const [deciding, setDeciding] = useState('')

  const askedRef = useRef<Schemas['QuestionCard'][]>([])
  const pendingRef = useRef<Schemas['ActionCard'][]>([])
  askedRef.current = asked
  pendingRef.current = pending

  const recorderRef = useRef<RecorderHandle | null>(null)
  const meterTimerRef = useRef<ReturnType<typeof setInterval> | null>(null)
  const discardRef = useRef(false)

  const clearMeterTimer = useCallback(() => {
    if (meterTimerRef.current) {
      clearInterval(meterTimerRef.current)
      meterTimerRef.current = null
    }
    setBars(SILENT_BARS)
  }, [])

  const stopSpeaking = useCallback(() => {
    try {
      void Speech.stop()
    } catch {
      // Ignore speech stop errors in tests or unsupported platforms.
    }
  }, [])

  const loadCards = useCallback(async () => {
    try {
      const [cards, questions] = await Promise.all([session.approvals(), session.questions()])
      setPending(cards)
      setAsked(questions)
      return { cards, questions }
    } catch {
      return { cards: pendingRef.current, questions: askedRef.current }
    }
  }, [session])

  const speakTurn = useCallback(
    (text: string, questions: Schemas['QuestionCard'][], cards: Schemas['ActionCard'][]) => {
      const spoken = spokenTurnText(text, questions, cards)
      if (!spoken) {
        setState('idle')
        return
      }
      stopSpeaking()
      setState('speaking')
      try {
        Speech.speak(spoken, {
          language: voiceLangForText(spoken),
          onDone: () => setState((now) => (now === 'speaking' ? 'idle' : now)),
          onStopped: () => setState((now) => (now === 'speaking' ? 'idle' : now)),
          onError: () => setState((now) => (now === 'speaking' ? 'idle' : now)),
        })
      } catch {
        setState('idle')
      }
    },
    [stopSpeaking],
  )

  const presentTurn = useCallback(
    async (turn: Schemas['TurnOut'] | null | undefined) => {
      const text = turn?.reply ?? ''
      setReply(text)
      const { cards, questions } = await loadCards()
      onUpdated?.()
      speakTurn(text, questions, cards)
    },
    [loadCards, onUpdated, speakTurn],
  )

  const answerQuestion = useCallback(
    async (card: Schemas['QuestionCard'], chosen: string[], other: string | null, skip = false) => {
      stopSpeaking()
      setState('thinking')
      setError('')
      setSettled('')
      setFocusApprovalHint(false)
      try {
        const turn = await session.answer(card.id, chosen, other, skip)
        await presentTurn(turn)
      } catch (e) {
        setError(e instanceof Error ? e.message : String(e))
        setState('idle')
      }
    },
    [presentTurn, session, stopSpeaking],
  )

  const decideApproval = useCallback(
    async (card: Schemas['ActionCard'], approve: boolean) => {
      if (deciding) return
      stopSpeaking()
      setDeciding(card.id)
      setError('')
      setSettled('')
      setFocusApprovalHint(false)
      try {
        const status = await session.decide(card.id, approve)
        setSettled(decisionText(status, approve))
        await loadCards()
        onUpdated?.()
        setState('idle')
      } catch (e) {
        setError(e instanceof Error ? e.message : String(e))
        setState('idle')
      } finally {
        setDeciding('')
      }
    },
    [deciding, loadCards, onUpdated, session, stopSpeaking],
  )

  /** Uses what was said or typed on the open card when it chooses: a question is answered, and
   * a yes to an approval only points at Approve (ADR 0010, 0035). True when the words were used. */
  const answerOpenCard = useCallback(
    async (words: string) => {
      const activeQuestion = askedRef.current[0]
      if (activeQuestion) {
        const matched = parseSpokenChoice(words, activeQuestion.options)
        if (matched) {
          await answerQuestion(activeQuestion, [matched], null)
          return true
        }
      }
      if (pendingRef.current[0] && isSpokenApprovalYes(words)) {
        setFocusApprovalHint(true)
        setState('idle')
        return true
      }
      return false
    },
    [answerQuestion],
  )

  const sendChat = useCallback(
    async (said: string) => {
      setState('thinking')
      try {
        const turn = await session.say(said)
        await presentTurn(turn)
      } catch (e) {
        setError(e instanceof Error ? e.message : String(e))
        setTyped((now) => now || said)
        setState('idle')
      }
    },
    [presentTurn, session],
  )

  const startListening = useCallback(async () => {
    stopSpeaking()
    clearMeterTimer()
    setError('')
    setSettled('')
    setFocusApprovalHint(false)
    discardRef.current = false

    try {
      const perm = await requestRecordingPermissionsAsync()
      if (!perm.granted) {
        setError('Microphone permission was denied. Type below instead.')
        setState('idle')
        return
      }
      await setAudioModeAsync({ allowsRecording: true, playsInSilentMode: true })
      const recorder = createRecorder()
      await recorder.prepareToRecordAsync()
      recorder.record()
      recorderRef.current = recorder
      setState('listening')
      setBars([35, 55, 45, 70, 50, 60, 40, 30])
      meterTimerRef.current = setInterval(() => {
        try {
          const st = recorder.getStatus()
          if (st.isRecording) setBars(dBToBars(st.metering))
        } catch {
          // Ignore status polling errors.
        }
      }, 150)
    } catch (e) {
      clearMeterTimer()
      setError(
        e instanceof Error && e.message
          ? e.message
          : 'Could not start microphone recording. Type below instead.',
      )
      setState('idle')
    }
  }, [clearMeterTimer, stopSpeaking])

  const finishListening = useCallback(async () => {
    const recorder = recorderRef.current
    recorderRef.current = null
    clearMeterTimer()
    if (!recorder) {
      setState('idle')
      return
    }
    setState('thinking')
    try {
      await recorder.stop()
      if (discardRef.current) {
        setState('idle')
        return
      }
      const uri = recorder.uri ?? recorder.getStatus().url
      if (!uri || !session.voice) {
        setError('No audio was recorded. Try speaking again or type below.')
        setState('idle')
        return
      }
      const clip = { uri, name: 'voice.m4a', type: 'audio/mp4' }
      // With a card open, only the words come back, so a spoken choice is not also a chat message.
      if ((askedRef.current.length > 0 || pendingRef.current.length > 0) && session.words) {
        const { transcript: words } = await session.words(clip)
        setTranscript(words)
        if (!(await answerOpenCard(words))) await sendChat(words)
        return
      }
      const out = await session.voice(clip, clientId())
      setTranscript(out.transcript)
      await presentTurn(out.turn)
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
      setState('idle')
    }
  }, [answerOpenCard, clearMeterTimer, presentTurn, sendChat, session])

  const closeSheet = useCallback(() => {
    discardRef.current = true
    const recorder = recorderRef.current
    recorderRef.current = null
    clearMeterTimer()
    if (recorder) {
      void recorder.stop().catch(() => {})
    }
    stopSpeaking()
    setState('idle')
    onClose()
  }, [clearMeterTimer, onClose, stopSpeaking])

  const sendTyped = async () => {
    const said = typed.trim()
    if (!said || state === 'thinking') return
    if (state === 'listening') {
      discardRef.current = true
      const rec = recorderRef.current
      recorderRef.current = null
      clearMeterTimer()
      if (rec) void rec.stop().catch(() => {})
    }
    stopSpeaking()
    setTyped('')
    setTranscript(said)
    setError('')
    setSettled('')
    setFocusApprovalHint(false)

    if (await answerOpenCard(said)) return
    await sendChat(said)
  }

  useEffect(() => {
    if (!open) return
    void loadCards()
    void startListening()
    return () => {
      discardRef.current = true
      const rec = recorderRef.current
      recorderRef.current = null
      clearMeterTimer()
      if (rec) void rec.stop().catch(() => {})
      stopSpeaking()
    }
  }, [open, clearMeterTimer, loadCards, startListening, stopSpeaking])

  if (!open) return null

  const statusLabel = {
    idle: 'Ready',
    listening: 'Listening',
    thinking: 'Thinking',
    speaking: 'Speaking',
  }[state]

  return (
    <Modal visible={open} transparent animationType="slide" onRequestClose={closeSheet}>
      <View
        style={{
          flex: 1,
          justifyContent: 'flex-end',
          backgroundColor: 'rgba(0, 0, 0, 0.5)',
        }}
      >
        <View
          accessibilityLabel="Talk to Sakha"
          style={{
            backgroundColor: color.surface,
            borderTopLeftRadius: radius.lg,
            borderTopRightRadius: radius.lg,
            padding: space.lg,
            maxHeight: '88%',
            gap: space.md,
          }}
        >
          <View
            style={{
              flexDirection: 'row',
              alignItems: 'center',
              justifyContent: 'space-between',
              gap: space.sm,
            }}
          >
            <View style={{ flexDirection: 'row', alignItems: 'center', gap: space.sm }}>
              <Text
                accessibilityRole="header"
                style={{ color: color.text, fontSize: font.size.lg, fontWeight: '700' }}
              >
                Talk to Sakha
              </Text>
              <Text
                accessibilityLiveRegion="polite"
                style={{
                  color: state === 'listening' ? color.accent : color.textMuted,
                  fontSize: font.size.sm,
                  fontWeight: '600',
                }}
              >
                {statusLabel}
              </Text>
            </View>
            <Button
              variant="quiet"
              label="Close"
              accessibilityLabel="Close voice sheet"
              onPress={closeSheet}
            />
          </View>

          <View
            accessibilityLabel="Audio level"
            style={{
              flexDirection: 'row',
              alignItems: 'center',
              justifyContent: 'center',
              gap: space.xs,
              height: 48,
              backgroundColor: color.surfaceMuted,
              borderRadius: radius.md,
              paddingHorizontal: space.md,
            }}
          >
            {BAR_SLOTS.map((slot, idx) => {
              const pct = state === 'listening' ? (bars[idx] ?? 12) : state === 'speaking' ? 45 : 15
              return (
                <View
                  key={slot}
                  style={{
                    width: 6,
                    height: Math.max(6, Math.round((pct / 100) * 38)),
                    borderRadius: radius.pill,
                    backgroundColor:
                      state === 'listening' || state === 'speaking'
                        ? color.accent
                        : color.textMuted,
                  }}
                />
              )
            })}
          </View>

          <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: space.sm }}>
            {state === 'listening' ? (
              <Button label="Done speaking" onPress={() => void finishListening()} />
            ) : (
              <Button
                label="Listen again"
                disabled={state === 'thinking'}
                onPress={() => void startListening()}
              />
            )}
            {state === 'speaking' ? (
              <Button
                variant="secondary"
                label="Stop speaking"
                onPress={() => {
                  stopSpeaking()
                  setState('idle')
                }}
              />
            ) : null}
          </View>

          <ScrollView style={{ flexGrow: 0 }} contentContainerStyle={{ gap: space.sm }}>
            {transcript ? (
              <Text style={{ color: color.text, fontSize: font.size.md }}>
                <Text style={{ color: color.textMuted }}>You said: </Text>
                {transcript}
              </Text>
            ) : null}

            {reply ? (
              <Text style={{ color: color.text, fontSize: font.size.md }}>
                <Text style={{ color: color.textMuted }}>Sakha: </Text>
                {reply}
              </Text>
            ) : null}

            {focusApprovalHint ? (
              <Text
                accessibilityLiveRegion="polite"
                style={{ color: color.accent, fontSize: font.size.sm, fontWeight: '600' }}
              >
                Tap Approve to confirm this action.
              </Text>
            ) : null}

            {settled ? (
              <Text
                accessibilityLiveRegion="polite"
                style={{ color: color.textMuted, fontSize: font.size.sm }}
              >
                {settled}
              </Text>
            ) : null}

            {error ? (
              <Text
                accessibilityLiveRegion="polite"
                style={{ color: color.danger, fontSize: font.size.sm }}
              >
                {error}
              </Text>
            ) : null}

            {pending.map((card) => (
              <ApprovalCard
                key={card.id}
                card={card}
                busy={deciding !== ''}
                onApprove={() => void decideApproval(card, true)}
                onReject={() => void decideApproval(card, false)}
              />
            ))}

            {asked.map((card) => (
              <QuestionCard
                key={card.id}
                card={card}
                busy={state === 'thinking'}
                onAnswer={(chosen, other) => void answerQuestion(card, chosen, other)}
                onSkip={() => void answerQuestion(card, [], null, true)}
              />
            ))}
          </ScrollView>

          <View style={{ flexDirection: 'row', alignItems: 'center', gap: space.sm }}>
            <TextInput
              accessibilityLabel="Type to Sakha"
              placeholder="Or type to Sakha..."
              placeholderTextColor={color.textMuted}
              value={typed}
              onChangeText={setTyped}
              onSubmitEditing={() => void sendTyped()}
              style={{
                flex: 1,
                minHeight: 44,
                borderWidth: 1,
                borderColor: color.border,
                borderRadius: radius.md,
                paddingHorizontal: space.md,
                color: color.text,
                fontSize: font.size.md,
              }}
            />
            <Button
              label="Send"
              disabled={state === 'thinking' || !typed.trim()}
              onPress={() => void sendTyped()}
            />
          </View>
        </View>
      </View>
    </Modal>
  )
}
