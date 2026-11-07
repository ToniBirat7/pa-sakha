import type { Schemas } from '@pa-sakha/ts-core'
import { argLabel, asSentence, factLabel, itemMeta, needsSecondStep } from '@pa-sakha/ts-core'
import { type ReactNode, useEffect, useState } from 'react'
import { Pressable, Text, TextInput, View } from 'react-native'
import { AccentFill } from './Backdrop'
import { useTheme } from './theme'

// The web kit's components (packages/ui) redrawn with native views on the same tokens.

export function Button({
  label,
  onPress,
  disabled = false,
  variant = 'primary',
  accessibilityLabel,
}: {
  label: string
  onPress: () => void
  disabled?: boolean
  variant?: 'primary' | 'secondary' | 'quiet'
  accessibilityLabel?: string
}) {
  const { color, radius, space, font } = useTheme()
  const filled = variant === 'primary'
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={accessibilityLabel ?? label}
      accessibilityState={{ disabled }}
      disabled={disabled}
      onPress={onPress}
      style={({ pressed }) => ({
        backgroundColor: filled && disabled ? color.surfaceMuted : 'transparent',
        borderColor: variant === 'secondary' ? color.border : 'transparent',
        borderWidth: 1,
        borderRadius: radius.md,
        paddingVertical: variant === 'primary' ? space.md : space.sm,
        paddingHorizontal: space.lg,
        opacity: disabled ? 0.5 : 1,
        alignItems: 'center',
        minHeight: 44,
        justifyContent: 'center',
        transform: [{ scale: pressed && !disabled ? 0.97 : 1 }],
      })}
    >
      {filled && !disabled ? <AccentFill radius={radius.md} /> : null}
      <Text
        style={{
          color: filled ? (disabled ? color.textMuted : color.accentText) : color.accent,
          fontSize: font.size.md,
          fontWeight: '600',
        }}
      >
        {label}
      </Text>
    </Pressable>
  )
}

export function Card({
  title,
  children,
  actions,
  accent = false,
}: {
  title?: string
  children: ReactNode
  actions?: ReactNode
  accent?: boolean
}) {
  const { color, radius, space, font } = useTheme()
  return (
    <View
      accessibilityLabel={title}
      style={{
        backgroundColor: color.surface,
        borderColor: accent ? color.accent : color.border,
        borderWidth: 1,
        borderRadius: radius.lg,
        padding: space.lg,
        gap: space.sm,
      }}
    >
      {title ? (
        <Text
          accessibilityRole="header"
          style={{ color: color.text, fontSize: font.size.lg, fontWeight: '700' }}
        >
          {title}
        </Text>
      ) : null}
      {children}
      {actions ? <View style={{ flexDirection: 'row', gap: space.sm }}>{actions}</View> : null}
    </View>
  )
}

const RITUAL_TITLE: Record<string, string> = {
  morning: 'Morning plan',
  evening: 'Evening check-in',
  weekly: 'Weekly review',
}

export function RitualCard({
  ritual,
  onAccept,
}: {
  ritual: Schemas['RitualOut']
  onAccept: () => void
}) {
  const { color, font, space } = useTheme()
  const [heading, ...rest] = ritual.text.split('\n')
  const accepted = ritual.status === 'accepted'
  const canAccept = ritual.kind === 'morning' && ritual.priorities.length > 0
  return (
    <Card
      accent
      title={RITUAL_TITLE[ritual.kind] ?? ritual.kind}
      actions={
        canAccept ? (
          accepted ? (
            <Text style={{ color: color.success, fontSize: font.size.md, fontWeight: '600' }}>
              Accepted
            </Text>
          ) : (
            <Button label="Accept plan" onPress={onAccept} />
          )
        ) : null
      }
    >
      <Text style={{ color: color.textMuted, fontSize: font.size.md }}>{heading}</Text>
      {ritual.priorities.length
        ? ritual.priorities.map((p, index) => (
            <Text key={p.item_id ?? p.title} style={{ color: color.text, fontSize: font.size.md }}>
              {index + 1}. {p.title}
              {p.why ? <Text style={{ color: color.textMuted }}> {p.why}</Text> : null}
            </Text>
          ))
        : rest.map((line) => (
            <Text key={line} style={{ color: color.text, fontSize: font.size.md }}>
              {line}
            </Text>
          ))}
      <View style={{ height: space.xs }} />
    </Card>
  )
}

export function ItemRow({
  item,
  onDone,
  onSnooze,
  onDrop,
}: {
  item: Schemas['ItemOut']
  onDone: () => void
  onSnooze?: () => void
  onDrop: () => void
}) {
  const { color, font, space } = useTheme()
  return (
    <View
      style={{
        paddingVertical: space.sm,
        borderTopColor: color.border,
        borderTopWidth: 1,
        gap: space.xs,
      }}
    >
      <Text style={{ color: color.text, fontSize: font.size.md }}>{item.title}</Text>
      <Text style={{ color: color.textMuted, fontSize: font.size.sm }}>{itemMeta(item)}</Text>
      <View style={{ flexDirection: 'row', gap: space.sm }}>
        <Button
          variant="secondary"
          label="Done"
          accessibilityLabel={`Done: ${item.title}`}
          onPress={onDone}
        />
        {onSnooze ? (
          <Button
            variant="quiet"
            label="Later"
            accessibilityLabel={`Later: ${item.title}`}
            onPress={onSnooze}
          />
        ) : null}
        <Button
          variant="quiet"
          label="Drop"
          accessibilityLabel={`Drop: ${item.title}`}
          onPress={onDrop}
        />
      </View>
    </View>
  )
}

/** One remembered fact with why, correct and delete, and "Right" when it is only a guess. */
export function FactRow({
  fact,
  onWhy,
  onCorrect,
  onDelete,
  onConfirm,
  onKeepOld,
}: {
  fact: Schemas['FactView']
  onWhy: () => void
  onCorrect: (value: string) => void
  onDelete: () => void
  onConfirm?: () => void
  onKeepOld?: () => void
}) {
  const { color, font, radius, space } = useTheme()
  const [editing, setEditing] = useState(false)
  const [checking, setChecking] = useState(false)
  const [draft, setDraft] = useState(fact.value)
  const label = factLabel(fact.subject, fact.predicate)
  const conflict = fact.replaces != null
  if (checking && onConfirm) {
    // A-61: a health, money or highly sensitive fact is shown in full before it is kept.
    return (
      <View style={{ paddingVertical: space.sm, borderTopColor: color.border, borderTopWidth: 1 }}>
        <Text style={{ color: color.text, fontSize: font.size.md }}>
          Keep this as true?{' '}
          <Text style={{ fontWeight: '600' }}>
            {label}: {fact.value}
          </Text>
        </Text>
        <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: space.xs }}>
          <Button
            label="Keep this"
            onPress={() => {
              setChecking(false)
              onConfirm()
            }}
          />
          <Button variant="quiet" label="Cancel" onPress={() => setChecking(false)} />
        </View>
      </View>
    )
  }
  return (
    <View style={{ paddingVertical: space.sm, borderTopColor: color.border, borderTopWidth: 1 }}>
      <Text style={{ color: color.textMuted, fontSize: font.size.sm }}>{label}</Text>
      {editing ? (
        <TextInput
          accessibilityLabel={`Correct ${label}`}
          value={draft}
          onChangeText={setDraft}
          style={{
            borderWidth: 1,
            borderColor: color.border,
            borderRadius: radius.sm,
            color: color.text,
            padding: space.sm,
            fontSize: font.size.md,
          }}
        />
      ) : (
        <Text style={{ color: color.text, fontSize: font.size.md, fontWeight: '600' }}>
          {fact.value}
          {fact.sensitivity === 'high' ? (
            <Text style={{ color: color.warning, fontWeight: '400' }}> sensitive</Text>
          ) : null}
          {fact.status === 'conflict' ? (
            <Text style={{ color: color.danger, fontWeight: '400' }}> conflict</Text>
          ) : null}
          {conflict ? (
            <Text style={{ color: color.textMuted, fontWeight: '400', fontSize: font.size.sm }}>
              {` Instead of: ${fact.replaces}`}
            </Text>
          ) : null}
        </Text>
      )}
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: space.xs }}>
        {editing ? (
          <>
            <Button
              label="Save"
              onPress={() => {
                onCorrect(draft)
                setEditing(false)
              }}
            />
            <Button variant="quiet" label="Cancel" onPress={() => setEditing(false)} />
          </>
        ) : (
          <>
            {onConfirm ? (
              <Button
                label={conflict ? 'Keep new' : 'Right'}
                accessibilityLabel={`Confirm ${label}`}
                onPress={needsSecondStep(fact) ? () => setChecking(true) : onConfirm}
              />
            ) : null}
            {conflict && onKeepOld ? (
              <Button
                variant="quiet"
                label="Keep old"
                accessibilityLabel={`Keep ${fact.replaces}`}
                onPress={onKeepOld}
              />
            ) : null}
            <Button
              variant="quiet"
              label="Why"
              accessibilityLabel={`Why ${label}`}
              onPress={onWhy}
            />
            <Button
              variant="quiet"
              label="Correct"
              accessibilityLabel={`Correct ${label}`}
              onPress={() => {
                setDraft(fact.value)
                setEditing(true)
              }}
            />
            <Button
              variant="quiet"
              label="Delete"
              accessibilityLabel={`Delete ${label}`}
              onPress={onDelete}
            />
          </>
        )}
      </View>
    </View>
  )
}

/** An action Sakha wants to take, waiting for the person (ADR 0010): the web kit's
 * ApprovalCard, with arguments from content the person did not write marked; an id is shown
 * as the goal, item or fact the API says it stands for. */
const OTHER = 'Something else'

/** An option the person chose by voice: `n` grows with each, so the same one said again on a
 * question that takes several is heard again. */
export type Spoken = { option: string; n: number }

/** ADR 0028: what Sakha asked instead of guessing. Two to four answers to pick from and
 * always the person's own words as one more; one answer unless the question takes several.
 * `spoken` lights an option as a tap on it would, so a choice said in Live shows before it is
 * sent. */
export function QuestionCard({
  card,
  busy = false,
  spoken = null,
  onAnswer,
  onSkip,
}: {
  card: Schemas['QuestionCard']
  busy?: boolean
  spoken?: Spoken | null
  onAnswer: (chosen: string[], other: string | null) => void
  onSkip: () => void
}) {
  const { color, font, radius, space } = useTheme()
  const [chosen, setChosen] = useState<string[]>([])
  const [writing, setWriting] = useState(false)
  const [other, setOther] = useState('')
  const role = card.multi ? 'checkbox' : 'radio'
  const said = writing ? other.trim() : ''
  const ready = !busy && (writing ? said.length > 0 : chosen.length > 0)
  const pick = (option: string) => {
    if (!card.multi) {
      setChosen([option])
      setWriting(false)
    } else {
      setChosen((now) =>
        now.includes(option) ? now.filter((o) => o !== option) : [...now, option],
      )
    }
  }
  useEffect(() => {
    if (!spoken) return
    if (card.multi) {
      setChosen((now) =>
        now.includes(spoken.option)
          ? now.filter((o) => o !== spoken.option)
          : [...now, spoken.option],
      )
    } else {
      setChosen([spoken.option])
      setWriting(false)
    }
  }, [spoken, card.multi])
  const write = () => {
    setWriting((now) => (card.multi ? !now : true))
    if (!card.multi) setChosen([])
  }
  const option = (label: string, on: boolean, onPress: () => void) => (
    <Pressable
      key={label}
      accessibilityRole={role}
      accessibilityLabel={label}
      accessibilityState={{ checked: on }}
      onPress={onPress}
      style={{
        minHeight: 44,
        justifyContent: 'center',
        paddingHorizontal: space.md,
        paddingVertical: space.sm,
        borderRadius: radius.md,
        borderWidth: 1,
        borderColor: on ? color.accent : color.border,
        backgroundColor: on ? color.accentSoft : 'transparent',
      }}
    >
      <Text style={{ color: on ? color.accent : color.text, fontSize: font.size.md }}>{label}</Text>
    </Pressable>
  )
  return (
    <Card
      title={card.question}
      accent
      actions={
        <>
          <Button
            label="Answer"
            accessibilityLabel={`Answer: ${card.header}`}
            disabled={!ready}
            onPress={() => onAnswer(chosen, said || null)}
          />
          <Button
            label="Skip"
            accessibilityLabel={`Skip: ${card.header}`}
            variant="quiet"
            disabled={busy}
            onPress={onSkip}
          />
        </>
      }
    >
      <Text style={{ color: color.textMuted, fontSize: font.size.sm }}>
        {card.header}
        {card.tainted ? ' (asked after content you did not write)' : ''}
        {card.multi ? '. Pick all that fit.' : ''}
      </Text>
      <View accessibilityRole={card.multi ? undefined : 'radiogroup'} style={{ gap: space.xs }}>
        {card.options.map((o) => option(o, chosen.includes(o), () => pick(o)))}
        {option(OTHER, writing, write)}
      </View>
      {writing ? (
        <TextInput
          accessibilityLabel={`${OTHER}: ${card.question}`}
          maxLength={500}
          value={other}
          onChangeText={setOther}
          style={{
            minHeight: 44,
            color: color.text,
            fontSize: font.size.md,
            borderColor: color.border,
            borderWidth: 1,
            borderRadius: radius.md,
            paddingHorizontal: space.md,
          }}
        />
      ) : null}
    </Card>
  )
}

export function ApprovalCard({
  card,
  busy = false,
  onApprove,
  onReject,
}: {
  card: Schemas['ActionCard']
  /** While the decision is on its way: a second press must not decide twice. */
  busy?: boolean
  onApprove: () => void
  onReject: () => void
}) {
  const { color, font } = useTheme()
  const tool = card.tool.replaceAll('_', ' ')
  return (
    <Card
      title={`Approve: ${tool}`}
      accent={card.tainted}
      actions={
        <>
          <Button
            label="Approve"
            accessibilityLabel={`Approve ${tool}`}
            disabled={busy}
            onPress={onApprove}
          />
          <Button
            label="Reject"
            accessibilityLabel={`Reject ${tool}`}
            variant="secondary"
            disabled={busy}
            onPress={onReject}
          />
        </>
      }
    >
      <Text style={{ color: color.textMuted, fontSize: font.size.sm }}>
        {asSentence(card.reason)}
      </Text>
      {Object.entries(card.args).map(([key, value]) => (
        <Text key={key} style={{ color: color.text, fontSize: font.size.md }}>
          {argLabel(key)}: {card.names?.[key] ?? String(value)}
          {card.provenance[key] === 'untrusted' ? ' (from content you did not write)' : ''}
        </Text>
      ))}
    </Card>
  )
}
