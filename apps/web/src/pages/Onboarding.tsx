import { READERS, READERS_TITLE } from '@pa-sakha/ts-core'
import { Button, Card } from '@pa-sakha/ui'
import { type FormEvent, useEffect, useState } from 'react'
import { api, errorText, must, type Schemas, zone } from '../api'

type Question = Schemas['QuestionOut']
type Welcome = Schemas['WelcomeOut']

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

function Field({
  question,
  value,
  onChange,
}: {
  question: Question
  value: string
  onChange: (value: string) => void
}) {
  const id = `q-${question.id}`
  const label = (
    <label className="app-label" htmlFor={id}>
      {question.prompt}
    </label>
  )
  switch (question.kind) {
    case 'time':
      return (
        <div className="app-field">
          {label}
          <input
            id={id}
            className="ps-input"
            type="time"
            value={value}
            onChange={(e) => onChange(e.target.value)}
          />
        </div>
      )
    case 'list':
      return (
        <div className="app-field">
          {label}
          <textarea
            id={id}
            className="ps-input"
            rows={3}
            value={value}
            onChange={(e) => onChange(e.target.value)}
          />
          <span className="ps-muted ps-small">One per line.</span>
        </div>
      )
    case 'choice':
      return (
        <div className="app-field">
          {label}
          <select
            id={id}
            className="ps-input"
            value={value}
            onChange={(e) => onChange(e.target.value)}
          >
            {question.choices.map((choice) => (
              <option key={choice} value={choice}>
                {choice.charAt(0).toUpperCase() + choice.slice(1)}
              </option>
            ))}
          </select>
        </div>
      )
    default:
      return (
        <div className="app-field">
          {label}
          <input
            id={id}
            className="ps-input"
            value={value}
            required={question.id === 'name'}
            onChange={(e) => onChange(e.target.value)}
          />
        </div>
      )
  }
}

export function Onboarding({ onDone }: { onDone: () => Promise<void> }) {
  const [questions, setQuestions] = useState<Question[]>([])
  const [answers, setAnswers] = useState<Record<string, string>>({ ...DEFAULTS })
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [welcome, setWelcome] = useState<Welcome | null>(null)

  useEffect(() => {
    must(api.GET('/v1/onboarding'))
      .then((interview) => setQuestions(interview.questions))
      .catch((e: unknown) => setError(errorText(e)))
  }, [])

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      const body = {
        timezone: zone,
        answers: {
          name: answers.name?.trim() ?? '',
          role: answers.role?.trim() ?? '',
          morning_at: answers.morning_at ?? DEFAULTS.morning_at,
          evening_at: answers.evening_at ?? DEFAULTS.evening_at,
          goals: lines(answers.goals).slice(0, 3),
          people: lines(answers.people).slice(0, 5),
          style: answers.style === 'detailed' ? ('detailed' as const) : ('brief' as const),
          weekly_day: answers.weekly_day ?? 'Sunday',
        },
      }
      setWelcome(await must(api.POST('/v1/onboarding', { body })))
    } catch (e) {
      setError(errorText(e))
    } finally {
      setBusy(false)
    }
  }

  if (welcome) {
    return (
      <Card
        title={welcome.crisis ? 'Before anything else' : 'You are set up'}
        tone={welcome.crisis ? 'danger' : 'accent'}
        label="Welcome"
        actions={
          welcome.crisis ? (
            <Button variant="secondary" onClick={() => setWelcome(null)}>
              Back to the questions
            </Button>
          ) : (
            <Button onClick={() => void onDone()}>See today's plan</Button>
          )
        }
      >
        <p>{welcome.message}</p>
      </Card>
    )
  }

  return (
    <form onSubmit={(e) => void submit(e)} aria-label="Getting to know you">
      <h1 className="app-title">Getting to know you</h1>
      <p className="ps-muted">Eight quick questions, so your first plan fits your day.</p>
      <Card title={READERS_TITLE} label={READERS_TITLE}>
        {READERS.map((line) => (
          <p key={line} className="ps-small">
            {line}
          </p>
        ))}
      </Card>
      <Card>
        {questions.map((q) => (
          <Field
            key={q.id}
            question={q}
            value={answers[q.id] ?? ''}
            onChange={(value) => setAnswers({ ...answers, [q.id]: value })}
          />
        ))}
        {error ? <p role="alert">{error}</p> : null}
        <div className="ps-card-actions">
          <Button type="submit" disabled={busy || !questions.length}>
            {busy ? 'Making your plan' : 'Make my first plan'}
          </Button>
        </div>
      </Card>
    </form>
  )
}
