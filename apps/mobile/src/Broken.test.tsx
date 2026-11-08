import { fireEvent, render, screen } from '@testing-library/react-native'
import { ErrorBoundary } from './Broken'

it('shows what broke and opens the screen again', async () => {
  const retry = jest.fn(() => Promise.resolve())
  render(<ErrorBoundary error={new URIError('URI malformed')} retry={retry} />)
  expect(await screen.findByText('This screen stopped working.')).toBeTruthy()
  fireEvent.press(screen.getByText('Open it again'))
  expect(retry).toHaveBeenCalledTimes(1)
})
