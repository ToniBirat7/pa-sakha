import { fireEvent, render, screen } from '@testing-library/react-native'
import { Text } from 'react-native'
import { resolveTheme, ThemeProvider, useTheme } from './theme'

it('follows the system scheme unless light or dark is chosen', () => {
  expect(resolveTheme('system', 'dark')).toBe('dark')
  expect(resolveTheme('system', 'light')).toBe('light')
  expect(resolveTheme('system', null)).toBe('light')
  expect(resolveTheme('light', 'dark')).toBe('light')
  expect(resolveTheme('dark', 'light')).toBe('dark')
})

it('waits for the saved choice before drawing its children', async () => {
  let finish: ((choice: string | null) => void) | undefined
  const store = {
    get: jest.fn((key: string) =>
      key === 'pa-sakha-theme'
        ? new Promise<string | null>((resolve) => {
            finish = resolve
          })
        : Promise.resolve(null),
    ),
    set: jest.fn(() => Promise.resolve()),
    remove: jest.fn(() => Promise.resolve()),
  }
  function Probe() {
    const { scheme } = useTheme()
    return <Text>{scheme}</Text>
  }
  render(
    <ThemeProvider store={store}>
      <Probe />
    </ThemeProvider>,
  )
  expect(screen.queryByText('dark')).toBeNull()
  expect(screen.queryByText('light')).toBeNull()
  finish?.('dark')
  expect(await screen.findByText('dark')).toBeOnTheScreen()
})

it('draws the saved palette, Classic when none is saved, and keeps a new choice', async () => {
  const saved: Record<string, string> = { 'pa-sakha-palette': 'midnight', 'pa-sakha-theme': 'dark' }
  const store = {
    get: jest.fn((key: string) => Promise.resolve(saved[key] ?? null)),
    set: jest.fn((key: string, value: string) => {
      saved[key] = value
      return Promise.resolve()
    }),
    remove: jest.fn(() => Promise.resolve()),
  }
  function Probe() {
    const { palette, color, choosePalette } = useTheme()
    return (
      <Text onPress={() => choosePalette('sky')}>
        {palette} {color.bg}
      </Text>
    )
  }
  render(
    <ThemeProvider store={store}>
      <Probe />
    </ThemeProvider>,
  )
  fireEvent.press(await screen.findByText('midnight #000000'))
  expect(await screen.findByText('sky #131416')).toBeOnTheScreen()
  expect(saved['pa-sakha-palette']).toBe('sky')

  const empty = { ...store, get: jest.fn(() => Promise.resolve(null)) }
  screen.unmount()
  render(
    <ThemeProvider store={empty}>
      <Probe />
    </ThemeProvider>,
  )
  expect(await screen.findByText('classic #FFFFFF')).toBeOnTheScreen()
})
