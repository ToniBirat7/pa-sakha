import { PIECE_FRAMES, pieces, wordsOf } from './live'

const loud = () => new Int16Array(1600).fill(12_000).buffer
const quiet = () => new Int16Array(1600).fill(30).buffer

describe('a stream the socket could not hear, as clips', () => {
  it('stays one clip up to PIECE_FRAMES', () => {
    const frames = Array.from({ length: PIECE_FRAMES }, loud)
    expect(pieces(frames).map((p) => p.length)).toEqual([PIECE_FRAMES])
    expect(pieces([])).toEqual([])
  })

  it('cuts a longer one at its quietest frame near each end, keeping every frame in order', () => {
    const frames = Array.from({ length: 1200 }, loud)
    frames[459] = quiet() // a breath 46 s in: the first cut falls after it
    const cut = pieces(frames)
    expect(cut.map((p) => p.length)).toEqual([460, 500, 240])
    expect(cut.flat()).toEqual(frames)
  })

  it('hears each clip in order and joins the words', async () => {
    const heard: string[] = []
    const words = await wordsOf(
      [{ uri: 'a' }, { uri: 'b' }, { uri: 'c' }].map((f) => ({
        ...f,
        name: 'v',
        type: 'audio/wav',
      })),
      async (file) => {
        heard.push(file.uri)
        return { transcript: file.uri === 'b' ? '  ' : ` ${file.uri} said ` }
      },
    )
    expect(heard).toEqual(['a', 'b', 'c'])
    expect(words).toBe('a said c said')
  })
})
