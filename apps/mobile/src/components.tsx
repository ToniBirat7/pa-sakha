import type { Schemas } from '@pa-sakha/ts-core'
import { itemMeta } from '@pa-sakha/ts-core'
import type { ReactNode } from 'react'
import { Pressable, Text, View } from 'react-native'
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
