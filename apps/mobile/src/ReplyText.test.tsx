import { fireEvent, render, screen } from '@testing-library/react-native'
import { useState } from 'react'
import { Image, Linking } from 'react-native'
import { LinkSheet, ReplyText } from './ReplyText'
import { ThemeProvider } from './theme'

function Screen({ text, final }: { text: string; final: boolean }) {
  const [opening, setOpening] = useState<string | null>(null)
  return (
    <>
      <ReplyText text={text} final={final} onLink={setOpening} />
      <LinkSheet href={opening} onClose={() => setOpening(null)} />
    </>
  )
}

const draw = (text: string, final = true) =>
  render(
    <ThemeProvider>
      <Screen text={text} final={final} />
    </ThemeProvider>,
  )

describe('ReplyText on the phone', () => {
  afterEach(() => jest.restoreAllMocks())

  it('draws a heading, a numbered list with bold and a table that scrolls sideways', async () => {
    draw('## Today\n\n1. **Bank** at 10\n2. Call Sita\n\n| Item | Rs |\n|--|--|\n| Rice | 120 |')
    expect(await screen.findByRole('heading', { name: 'Today' })).toBeOnTheScreen()
    expect(screen.getByText('1.')).toBeOnTheScreen()
    expect(screen.getByText('Bank')).toBeOnTheScreen()
    expect(screen.getByLabelText('Table')).toBeOnTheScreen()
    expect(screen.getByText('Rice')).toBeOnTheScreen()
  })

  it('never draws a picture, and opens a link only after the sheet', async () => {
    const open = jest.spyOn(Linking, 'openURL').mockResolvedValue(true)
    draw('![x](https://evil.example/p?d=1) and [the menu](https://example.com/m)')
    expect(screen.UNSAFE_queryAllByType(Image)).toHaveLength(0)
    const links = await screen.findAllByRole('link')
    expect(links).toHaveLength(2) // the picture is a link to tap, never an image
    fireEvent.press(screen.getByRole('link', { name: 'the menu (example.com)' }))
    expect(open).not.toHaveBeenCalled()
    expect(screen.getByText('https://example.com/m')).toBeOnTheScreen()
    fireEvent.press(screen.getByRole('button', { name: 'Open' }))
    expect(open).toHaveBeenCalledWith('https://example.com/m')
  })

  it('shows no stars while a bold is still being written', async () => {
    draw('आज **दस बजे', false)
    expect(await screen.findByText('दस बजे')).toBeOnTheScreen()
    expect(screen.queryByText(/\*\*/)).toBeNull()
  })
})
