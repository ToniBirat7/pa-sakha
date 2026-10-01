import type { Schemas } from '@pa-sakha/ts-core'
import { itemMeta } from '@pa-sakha/ts-core'
import { type ReactNode, useState } from 'react'
import { Pressable, Text, TextInput, View } from 'react-native'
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
      style={{
        backgroundColor: filled ? color.accent : 'transparent',
        borderColor: variant === 'secondary' ? color.border : 'transparent',
        borderWidth: 1,
        borderRadius: radius.md,
        paddingVertical: variant === 'primary' ? space.md : space.sm,
        paddingHorizontal: space.lg,
        opacity: disabled ? 0.5 : 1,
        alignItems: 'center',
        minHeight: 44,
        justifyContent: 'center',
      }}
    >
      <Text
        style={{
          color: filled ? color.accentText : color.accent,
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
}: {
  fact: Schemas['FactView']
  onWhy: () => void
  onCorrect: (value: string) => void
  onDelete: () => void
  onConfirm?: () => void
}) {
  const { color, font, radius, space } = useTheme()
  const [editing, setEditing] = useState(false)
  const [draft, setDraft] = useState(fact.value)
  const label = `${fact.subject}, ${fact.predicate}`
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
              <Button label="Right" accessibilityLabel={`Confirm ${label}`} onPress={onConfirm} />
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
export function ApprovalCard({
  card,
  onApprove,
  onReject,
}: {
  card: Schemas['ActionCard']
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
          <Button label="Approve" accessibilityLabel={`Approve ${tool}`} onPress={onApprove} />
          <Button
            label="Reject"
            accessibilityLabel={`Reject ${tool}`}
            variant="secondary"
            onPress={onReject}
          />
        </>
      }
    >
      <Text style={{ color: color.textMuted, fontSize: font.size.sm }}>{card.reason}</Text>
      {Object.entries(card.args).map(([key, value]) => (
        <Text key={key} style={{ color: color.text, fontSize: font.size.md }}>
          {key}: {card.names?.[key] ?? String(value)}
          {card.provenance[key] === 'untrusted' ? ' (from content you did not write)' : ''}
        </Text>
      ))}
    </Card>
  )
}
