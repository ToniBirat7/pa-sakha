import type { ReactElement } from 'react'
import type { StyleProp, ViewStyle } from 'react-native'
import Svg, { Circle, Line, Path, Rect } from 'react-native-svg'
import { useTheme } from './theme'

/**
 * Lucide icon paths (ISC License, Cole Bemis / Lucide Contributors, see LUCIDE-LICENSE).
 * Standardized at 24 dp viewBox, 1.75 stroke width per design spec (Report 39, A30).
 */
export type IconName =
  | 'menu'
  | 'calendar'
  | 'search'
  | 'message'
  | 'book'
  | 'file'
  | 'link'
  | 'settings'
  | 'arrow-left'
  | 'back'
  | 'arrow-up'
  | 'send'
  | 'plus'
  | 'microphone'
  | 'mic'
  | 'microphone-off'
  | 'mic-off'
  | 'audio-lines'
  | 'x'
  | 'copy'
  | 'volume'
  | 'flag'
  | 'check'
  | 'keyboard'
  | 'pause'
  | 'stop'
  | 'refresh'

type IconRenderer = (stroke: string, sw: number) => ReactElement

const ICONS: Record<IconName, IconRenderer> = {
  menu: (stroke, sw) => (
    <>
      <Line x1="4" y1="12" x2="20" y2="12" stroke={stroke} strokeWidth={sw} />
      <Line x1="4" y1="6" x2="20" y2="6" stroke={stroke} strokeWidth={sw} />
      <Line x1="4" y1="18" x2="20" y2="18" stroke={stroke} strokeWidth={sw} />
    </>
  ),
  calendar: (stroke, sw) => (
    <>
      <Rect x="3" y="4" width="18" height="18" rx="2" stroke={stroke} strokeWidth={sw} />
      <Line x1="16" y1="2" x2="16" y2="6" stroke={stroke} strokeWidth={sw} />
      <Line x1="8" y1="2" x2="8" y2="6" stroke={stroke} strokeWidth={sw} />
      <Line x1="3" y1="10" x2="21" y2="10" stroke={stroke} strokeWidth={sw} />
    </>
  ),
  search: (stroke, sw) => (
    <>
      <Circle cx="11" cy="11" r="8" stroke={stroke} strokeWidth={sw} />
      <Path d="m21 21-4.3-4.3" stroke={stroke} strokeWidth={sw} />
    </>
  ),
  message: (stroke, sw) => (
    <Path
      d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"
      stroke={stroke}
      strokeWidth={sw}
    />
  ),
  book: (stroke, sw) => (
    <>
      <Path
        d="M4 19.5v-15A2.5 2.5 0 0 1 6.5 2H20v20H6.5a2.5 2.5 0 0 1-2.5-2.5Z"
        stroke={stroke}
        strokeWidth={sw}
      />
      <Path d="M6 6h10" stroke={stroke} strokeWidth={sw} />
      <Path d="M6 10h10" stroke={stroke} strokeWidth={sw} />
    </>
  ),
  file: (stroke, sw) => (
    <>
      <Path
        d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z"
        stroke={stroke}
        strokeWidth={sw}
      />
      <Path d="M14 2v4a2 2 0 0 0 2 2h4" stroke={stroke} strokeWidth={sw} />
    </>
  ),
  link: (stroke, sw) => (
    <>
      <Path
        d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"
        stroke={stroke}
        strokeWidth={sw}
      />
      <Path
        d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"
        stroke={stroke}
        strokeWidth={sw}
      />
    </>
  ),
  settings: (stroke, sw) => (
    <>
      <Path
        d="M12.22 2h-.44a2 2 0 0 0-2 2v.18a2 2 0 0 1-1 1.73l-.43.25a2 2 0 0 1-2 0l-.15-.08a2 2 0 0 0-2.73.73l-.22.38a2 2 0 0 0 .73 2.73l.15.1a2 2 0 0 1 1 1.72v.51a2 2 0 0 1-1 1.74l-.15.09a2 2 0 0 0-.73 2.73l.22.38a2 2 0 0 0 2.73.73l.15-.08a2 2 0 0 1 2 0l.43.25a2 2 0 0 1 1 1.73V20a2 2 0 0 0 2 2h.44a2 2 0 0 0 2-2v-.18a2 2 0 0 1 1-1.73l.43-.25a2 2 0 0 1 2 0l.15.08a2 2 0 0 0 2.73-.73l.22-.39a2 2 0 0 0-.73-2.73l-.15-.08a2 2 0 0 1-1-1.74v-.5a2 2 0 0 1 1-1.74l.15-.09a2 2 0 0 0 .73-2.73l-.22-.38a2 2 0 0 0-2.73-.73l-.15.08a2 2 0 0 1-2 0l-.43-.25a2 2 0 0 1-1-1.73V4a2 2 0 0 0-2-2z"
        stroke={stroke}
        strokeWidth={sw}
      />
      <Circle cx="12" cy="12" r="3" stroke={stroke} strokeWidth={sw} />
    </>
  ),
  'arrow-left': (stroke, sw) => (
    <>
      <Path d="m12 19-7-7 7-7" stroke={stroke} strokeWidth={sw} />
      <Path d="M19 12H5" stroke={stroke} strokeWidth={sw} />
    </>
  ),
  'arrow-up': (stroke, sw) => (
    <>
      <Path d="m5 12 7-7 7 7" stroke={stroke} strokeWidth={sw} />
      <Path d="M12 19V5" stroke={stroke} strokeWidth={sw} />
    </>
  ),
  plus: (stroke, sw) => (
    <>
      <Path d="M5 12h14" stroke={stroke} strokeWidth={sw} />
      <Path d="M12 5v14" stroke={stroke} strokeWidth={sw} />
    </>
  ),
  microphone: (stroke, sw) => (
    <>
      <Path
        d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z"
        stroke={stroke}
        strokeWidth={sw}
      />
      <Path d="M19 10v2a7 7 0 0 1-14 0v-2" stroke={stroke} strokeWidth={sw} />
      <Line x1="12" y1="19" x2="12" y2="22" stroke={stroke} strokeWidth={sw} />
    </>
  ),
  'microphone-off': (stroke, sw) => (
    <>
      <Line x1="2" y1="2" x2="22" y2="22" stroke={stroke} strokeWidth={sw} />
      <Path d="M18.89 13.23A7.12 7.12 0 0 0 19 12v-2" stroke={stroke} strokeWidth={sw} />
      <Path d="M5 10v2a7 7 0 0 0 12 5" stroke={stroke} strokeWidth={sw} />
      <Path d="M15 9.34V5a3 3 0 0 0-5.68-1.33" stroke={stroke} strokeWidth={sw} />
      <Path d="M9 9v3a3 3 0 0 0 5.12 2.12" stroke={stroke} strokeWidth={sw} />
      <Line x1="12" y1="19" x2="12" y2="22" stroke={stroke} strokeWidth={sw} />
    </>
  ),
  'audio-lines': (stroke, sw) => (
    <>
      <Path d="M2 10v3" stroke={stroke} strokeWidth={sw} />
      <Path d="M6 6v11" stroke={stroke} strokeWidth={sw} />
      <Path d="M10 3v18" stroke={stroke} strokeWidth={sw} />
      <Path d="M14 8v7" stroke={stroke} strokeWidth={sw} />
      <Path d="M18 5v13" stroke={stroke} strokeWidth={sw} />
      <Path d="M22 10v3" stroke={stroke} strokeWidth={sw} />
    </>
  ),
  x: (stroke, sw) => (
    <>
      <Path d="M18 6 6 18" stroke={stroke} strokeWidth={sw} />
      <Path d="m6 6 12 12" stroke={stroke} strokeWidth={sw} />
    </>
  ),
  copy: (stroke, sw) => (
    <>
      <Rect x="8" y="8" width="14" height="14" rx="2" ry="2" stroke={stroke} strokeWidth={sw} />
      <Path
        d="M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2"
        stroke={stroke}
        strokeWidth={sw}
      />
    </>
  ),
  volume: (stroke, sw) => (
    <>
      <Path
        d="M11 4.702a.705.705 0 0 0-1.203-.498L6.413 7.587A1.4 1.4 0 0 1 5.416 8H3a1 1 0 0 0-1 1v6a1 1 0 0 0 1 1h2.416a1.4 1.4 0 0 1 .997.413l3.383 3.384A.705.705 0 0 0 11 20.301z"
        stroke={stroke}
        strokeWidth={sw}
      />
      <Path d="M16 9a5 5 0 0 1 0 6" stroke={stroke} strokeWidth={sw} />
      <Path d="M19.364 5.636a9 9 0 0 1 0 12.728" stroke={stroke} strokeWidth={sw} />
    </>
  ),
  flag: (stroke, sw) => (
    <>
      <Path
        d="M4 15s1-1 4-1 5 2 8 2 4-1 4-1V3s-1 1-4 1-5-2-8-2-4 1-4 1z"
        stroke={stroke}
        strokeWidth={sw}
      />
      <Line x1="4" y1="22" x2="4" y2="15" stroke={stroke} strokeWidth={sw} />
    </>
  ),
  check: (stroke, sw) => <Path d="M20 6 9 17l-5-5" stroke={stroke} strokeWidth={sw} />,
  keyboard: (stroke, sw) => (
    <>
      <Rect x="2" y="4" width="20" height="16" rx="2" stroke={stroke} strokeWidth={sw} />
      <Path
        d="M6 8h.01M10 8h.01M14 8h.01M18 8h.01M8 12h.01M12 12h.01M16 12h.01M7 16h10"
        stroke={stroke}
        strokeWidth={sw}
      />
    </>
  ),
  back: (stroke, sw) => (
    <>
      <Path d="m12 19-7-7 7-7" stroke={stroke} strokeWidth={sw} />
      <Path d="M19 12H5" stroke={stroke} strokeWidth={sw} />
    </>
  ),
  send: (stroke, sw) => (
    <>
      <Path d="m5 12 7-7 7 7" stroke={stroke} strokeWidth={sw} />
      <Path d="M12 19V5" stroke={stroke} strokeWidth={sw} />
    </>
  ),
  mic: (stroke, sw) => (
    <>
      <Path
        d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z"
        stroke={stroke}
        strokeWidth={sw}
      />
      <Path d="M19 10v2a7 7 0 0 1-14 0v-2" stroke={stroke} strokeWidth={sw} />
      <Line x1="12" y1="19" x2="12" y2="22" stroke={stroke} strokeWidth={sw} />
    </>
  ),
  pause: (stroke, sw) => (
    <>
      <Rect x="6" y="4" width="4" height="16" rx="1" stroke={stroke} strokeWidth={sw} />
      <Rect x="14" y="4" width="4" height="16" rx="1" stroke={stroke} strokeWidth={sw} />
    </>
  ),
  stop: (stroke, sw) => (
    <Rect x="5" y="5" width="14" height="14" rx="2" stroke={stroke} strokeWidth={sw} />
  ),
  refresh: (stroke, sw) => (
    <>
      <Path d="M21 12a9 9 0 1 1-2.64-6.36" stroke={stroke} strokeWidth={sw} />
      <Path d="M21 3v6h-6" stroke={stroke} strokeWidth={sw} />
    </>
  ),
  'mic-off': (stroke, sw) => (
    <>
      <Line x1="2" y1="2" x2="22" y2="22" stroke={stroke} strokeWidth={sw} />
      <Path d="M18.89 13.23A7.12 7.12 0 0 0 19 12v-2" stroke={stroke} strokeWidth={sw} />
      <Path d="M5 10v2a7 7 0 0 0 12 5" stroke={stroke} strokeWidth={sw} />
      <Path d="M15 9.34V5a3 3 0 0 0-5.68-1.33" stroke={stroke} strokeWidth={sw} />
      <Path d="M9 9v3a3 3 0 0 0 5.12 2.12" stroke={stroke} strokeWidth={sw} />
      <Line x1="12" y1="19" x2="12" y2="22" stroke={stroke} strokeWidth={sw} />
    </>
  ),
}

export function Icon({
  name,
  size = 24,
  color,
  strokeWidth = 1.75,
  style,
}: {
  name: IconName
  size?: number
  color?: string
  strokeWidth?: number
  style?: StyleProp<ViewStyle>
}) {
  const { color: themeColor } = useTheme()
  const stroke = color ?? themeColor.text
  const renderIcon = ICONS[name] ?? ICONS.menu

  return (
    <Svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke={stroke}
      strokeWidth={strokeWidth}
      strokeLinecap="round"
      strokeLinejoin="round"
      style={style}
    >
      {renderIcon ? renderIcon(stroke, strokeWidth) : null}
    </Svg>
  )
}
