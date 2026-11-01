import type { ReactNode } from 'react'
import { Pressable, Text, View } from 'react-native'
import { Icon } from './Icon'
import { useTheme } from './theme'

/**
 * Unified screen header for secondary screens (Today, Knowledge, Documents, Connections, Settings).
 * Plain back icon button without a filled square or hairline divider (Report 39, A30).
 */
export function ScreenHeader({
  title,
  onBack,
  rightAction,
}: {
  title: string
  onBack?: (() => void) | undefined
  rightAction?: ReactNode | undefined
}) {
  const { color, font, space } = useTheme()

  return (
    <View
      style={{
        flexDirection: 'row',
        alignItems: 'center',
        paddingHorizontal: space.lg,
        paddingVertical: space.md,
        gap: space.md,
      }}
    >
      {onBack ? (
        <Pressable
          accessibilityRole="button"
          accessibilityLabel="Back to chat"
          onPress={onBack}
          hitSlop={8}
          style={{
            alignItems: 'center',
            justifyContent: 'center',
          }}
        >
          <Icon name="arrow-left" size={24} color={color.text} />
        </Pressable>
      ) : null}
      <Text
        accessibilityRole="header"
        style={{
          color: color.text,
          fontSize: font.size.lg,
          fontWeight: '600',
          flex: 1,
        }}
      >
        {title}
      </Text>
      {rightAction}
    </View>
  )
}
