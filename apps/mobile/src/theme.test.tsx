import { render, screen } from '@testing-library/react-native'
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
    get: jest.fn(
      () =>
        new Promise<string | null>((resolve) => {
          finish = resolve
        }),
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
