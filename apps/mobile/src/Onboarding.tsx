import type { Schemas } from '@pa-sakha/ts-core'
import { DateTimePickerAndroid } from '@react-native-community/datetimepicker'
import { useEffect, useState } from 'react'
import { Pressable, ScrollView, Text, TextInput, View } from 'react-native'
import { Button, Card } from './components'
import { devicePlatform } from './platform'
import { Readers } from './Readers'
import type { Session } from './session'
import { useTheme } from './theme'

export type OnboardingSession = Pick<Session, 'interview' | 'onboard'>

type Question = Schemas['QuestionOut']

// The same answers the web app sends (apps/web/src/pages/Onboarding.tsx).
const DEFAULTS = {
  morning_at: '07:30',
  evening_at: '21:00',
  style: 'brief',
  weekly_day: 'Sunday',
}

const lines = (value: string | undefined) =>
  (value ?? '')
    .split('\n')
    .map((line) => line.trim())
    .filter(Boolean)

const message = (e: unknown) => (e instanceof Error ? e.message : String(e))

const pad = (n: number) => String(n).padStart(2, '0')

/** Android's own clock dialog, opened from a button showing the current time. */
function pickTime(value: string, onChange: (value: string) => void) {
  const [hour = 7, minute = 30] = value.split(':').map(Number)
  DateTimePickerAndroid.open({
    mode: 'time',
    is24Hour: true,
    value: new Date(2026, 0, 1, hour, minute),
    onValueChange: (_event, date) => onChange(`${pad(date.getHours())}:${pad(date.getMinutes())}`),
  })
}

function Field({
  question,
  value,
  onChange,
}: {
  question: Question
  value: string
  onChange: (value: string) => void
}) {
  const { color, font, radius, space } = useTheme()
  const input = {
    borderWidth: 1,
    borderColor: color.border,
    borderRadius: radius.md,
    backgroundColor: color.surface,
    color: color.text,
    padding: space.md,
    fontSize: font.size.md,
  }
  const label = <Text style={{ color: color.text, fontSize: font.size.md }}>{question.prompt}</Text>
  switch (question.kind) {
    case 'time':
      return (
        <View style={{ gap: space.xs }}>
          {label}
          <Button
            variant="secondary"
            label={value}
            accessibilityLabel={`${question.prompt} ${value}`}
            onPress={() => pickTime(value, onChange)}
          />
        </View>
      )
    case 'list':
      return (
        <View style={{ gap: space.xs }}>
          {label}
          <TextInput
            accessibilityLabel={question.prompt}
            multiline
            style={{ ...input, minHeight: 80, textAlignVertical: 'top' }}
            value={value}
            onChangeText={onChange}
          />
          <Text style={{ color: color.textMuted, fontSize: font.size.sm }}>One per line.</Text>
        </View>
      )
    case 'choice':
      return (
        <View style={{ gap: space.xs }}>
          {label}
          <View
            accessibilityRole="radiogroup"
            style={{ flexDirection: 'row', flexWrap: 'wrap', gap: space.xs }}
          >
            {question.choices.map((choice) => {
              const on = choice === value
              return (
                <Pressable
                  key={choice}
                  accessibilityRole="radio"
                  accessibilityState={{ checked: on }}
                  onPress={() => onChange(choice)}
                  style={{
                    minHeight: 44,
                    justifyContent: 'center',
                    paddingHorizontal: space.md,
                    borderRadius: radius.pill,
                    borderWidth: 1,
                    borderColor: on ? color.accent : color.border,
                    backgroundColor: on ? color.accentSoft : 'transparent',
                  }}
                >
                  <Text style={{ color: on ? color.accent : color.text, fontSize: font.size.md }}>
                    {choice.charAt(0).toUpperCase() + choice.slice(1)}
                  </Text>
                </Pressable>
              )
            })}
          </View>
        </View>
      )
    default:
      return (
        <View style={{ gap: space.xs }}>
          {label}
          <TextInput
            accessibilityLabel={question.prompt}
            style={input}
            value={value}
            onChangeText={onChange}
          />
        </View>
      )
  }
}

/** Eight quick questions, so the first plan fits the person's day. */
export function Onboarding({
  session,
  onDone,
}: {
  session: OnboardingSession
  onDone: () => void
}) {
  const { color, font, space } = useTheme()
  const [questions, setQuestions] = useState<Question[]>([])
  const [answers, setAnswers] = useState<Record<string, string>>({ ...DEFAULTS })
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [welcome, setWelcome] = useState<Schemas['WelcomeOut'] | null>(null)

  useEffect(() => {
    session
      .interview()
      .then((interview) => setQuestions(interview.questions))
      .catch((e: unknown) => setError(message(e)))
  }, [session])

  const submit = async () => {
    setBusy(true)
    setError('')
    try {
      const name = answers.name?.trim() ?? ''
      const welcomeOut = await session.onboard({
        name,
        role: answers.role?.trim() ?? '',
        morning_at: answers.morning_at ?? DEFAULTS.morning_at,
        evening_at: answers.evening_at ?? DEFAULTS.evening_at,
        goals: lines(answers.goals).slice(0, 3),
        people: lines(answers.people).slice(0, 5),
        style: answers.style === 'detailed' ? 'detailed' : 'brief',
        weekly_day: answers.weekly_day ?? 'Sunday',
      })
      if (name) {
        await devicePlatform.vault.set('user_name', name).catch(() => {})
      }
      setWelcome(welcomeOut)
    } catch (e) {
      setError(message(e))
    } finally {
      setBusy(false)
    }
  }

  const title = { color: color.text, fontSize: font.size.xl, fontWeight: '700' as const }
  if (welcome) {
    return (
      <ScrollView
        style={{ flex: 1, backgroundColor: color.bg }}
        contentContainerStyle={{ padding: space.xl, gap: space.lg }}
      >
        <Card
          accent
          title={welcome.crisis ? 'Before anything else' : 'You are set up'}
          actions={
            welcome.crisis ? (
              <Button
                variant="secondary"
                label="Back to the questions"
                onPress={() => setWelcome(null)}
              />
            ) : (
              <Button label="See today's plan" onPress={onDone} />
            )
          }
        >
          <Text style={{ color: color.text, fontSize: font.size.md }}>{welcome.message}</Text>
        </Card>
      </ScrollView>
    )
  }

  return (
    <ScrollView
      style={{ flex: 1, backgroundColor: color.bg }}
      contentContainerStyle={{ padding: space.xl, gap: space.lg }}
      keyboardShouldPersistTaps="handled"
    >
      <Text accessibilityRole="header" style={title}>
        Getting to know you
      </Text>
      <Text style={{ color: color.textMuted, fontSize: font.size.md }}>
        Eight quick questions, so your first plan fits your day.
      </Text>
      <Readers />
      {questions.map((q) => (
        <Field
          key={q.id}
          question={q}
          value={answers[q.id] ?? ''}
          onChange={(value) => setAnswers((now) => ({ ...now, [q.id]: value }))}
        />
      ))}
      {error ? (
        <Text accessibilityRole="alert" style={{ color: color.danger, fontSize: font.size.md }}>
          {error}
        </Text>
      ) : null}
      <Button
        label={busy ? 'Making your plan' : 'Make my first plan'}
        disabled={busy || !questions.length || !answers.name?.trim()}
        onPress={() => void submit()}
      />
    </ScrollView>
  )
}
