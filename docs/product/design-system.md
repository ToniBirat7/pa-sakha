# Design system: Dusk

Accepted by the founder on 2026-10-31 (A-90 in [open-questions](../plan/open-questions.md)), from the page shown to them (Q-69), with the structure and the wave of [report 37](../research/37-redesign.md).
The values live in one place, [packages/ui/src/tokens.ts](../../packages/ui/src/tokens.ts): the web reads them as CSS variables (`themeCss()`), the Android app as values.
A component never uses a raw colour, size or duration; this page says what the tokens are for.

## Colour

A calm ground, one marigold accent, and the semantic colours for done, careful and destructive.
Both themes are designed, not inverted; the web follows the system theme unless the person chose one in Settings.

| Token | Light | Dark | For |
|---|---|---|---|
| `bg` | #F4F5F8 | #0E1320 | The page |
| `surface` | #FFFFFF | #161C2B | Cards, sheets, the composer |
| `surfaceMuted` | #E9ECF2 | #1E2638 | Quiet chips, a card inside a card |
| `text` | #131A27 | #EDEFF4 | Everything read |
| `textMuted` | #535C6E | #9AA3B5 | Dates, hints, secondary lines |
| `border` | #D3D8E2 | #2A3346 | Hairlines between rows and around cards |
| `accent` | #8F5300 | #F4B23E | The accent as text, icons, the current destination, a selected border |
| `accentFill` | #F4B23E | #F4B23E | Marigold surfaces: the primary button, your own chat bubble |
| `accentText` | #1A1205 | #1A1205 | Text on `accentFill` |
| `accentSoft` | #FBEBCB | #2E2614 | A tinted chip or highlighted row |
| `success`, `warning`, `danger` | #1F6B45, #7A4F00, #A8322A | #7FD1A4, #F2C66D, #F4978A | Done, needs care, forget or delete |
| `focus` | #8F5300 | #F4B23E | The keyboard focus ring |

Every text pair in `contrastPairs` meets WCAG AA (4.5:1), and the ui package's test fails when one does not.
The marigold is never text on a light ground (2.0:1); that is why light `accent` is the darker #8F5300.

The voice home is night in both themes: the dark palette's ground and text, so the wave reads the same in a bright room and a dark one.

### Palettes (A-91)

Since 2026-11-01 the person picks a palette, and separately light, dark or the system's choice (A-91).
Dusk, above, is one of four; the others share its token names, so a component reads `color.<token>` and never knows which palette is on.

| Palette | Light | Dark | Accent |
|---|---|---|---|
| Aurora (the default, A-94) | warm cream (#FBF8F4) with a marigold glow from the top right and a sky glow from the bottom left | #110E1A violet night with a coral and an indigo glow | marigold running into coral (#F4B23E to #F28C7A) on the main buttons and Live |
| Classic | white ground, light grey surfaces | #212121 ground, #303030 surfaces | black in light, near-white in dark, as the leading chat apps ([report 39](../research/39-chat-app-layout.md)) |
| Dusk | as above | as above | marigold |
| Midnight | Classic's | true black (#000000) for OLED screens | near-white |
| Sky | cool greys | #131416 ground | blue (#2257C4 in light, #A9C4F5 in dark) |

Every palette passes every `contrastPairs` pair in both forms; the ui package's test loops over all of them.
Both apps have the picker (Settings, Appearance) and start on `defaultPalette`.

Three tokens are decoration and never carry text: `glowA` and `glowB`, the two translucent glows painted behind every page (fixed radial gradients on the web, the `Backdrop` SVG on the phone), and `accentFillEnd`, where the primary fill's gradient ends.
`accentText` is held readable on both ends of that gradient.
The founder asked on 2026-11-03 for a page that is not plain white, with gradients and animation everywhere (A-94); the glows and the gradient are how that is said without a second accent.

## The voice dock and its wave

Talk and Live share one dark dock (the default palette's night, whatever the palette, so the wave's light adds up on it): the wave across the top, a status line, and two labelled buttons, the one thing a tap does now (Start talking, Mute, Unmute, Stop, Send, Try again) and End (the founder, 2026-11-07; report 55 section 4).
A tap on the wave does what the action button does.

The wave is three ribbons of light, one per wave colour (`wave.marigold`, `wave.rose`, `wave.sky`), each the sum of three travelling sinusoids under Gaussian windows that are born and die on their own clocks, mirrored about the centre line and added where they cross (`BlendMode.PLUS`), in the manner of the iOS 9 Siri wave (report 55 section 2).
It is drawn by the native `SakhaWaveView` on the phone each animation frame, never by a React render per frame; the rest amplitude is 0.12 of the half height and the floor while sound is expected 0.26, so idle and active read as two states.

| State | What the wave does |
|---|---|
| Resting | A slow breath: Sakha is there and ready |
| Listening | Follows your voice, up to its full height |
| Thinking | Draws in to the centre and shimmers faster, the marigold ribbon turned sky |
| Speaking | Follows Sakha's voice: the server sends the voice's loudness as `level` events, applied at the player's position (a native track that reads the level at the loudspeaker is report 55's step 4) |
| Trouble | A still line in rose |

With reduced motion the wave stands still and only its brightness follows the level.

## Type

Anek Latin and Anek Devanagari, one design for both scripts (OFL-1.1, A-88), self-hosted from the `@fontsource-variable` packages so a page asks no font server for anything; JetBrains Mono for small labels and figures.
Sizes: 13, 15 (body), 18, 24, 30 and 40 (the voice home's words).
Line height 1.6 everywhere, because Devanagari's marks above and below the line need it.
Lines of running text stay under about 70 characters.

## Space, shape and motion

Space steps of 4, 8, 12, 16, 24 and 32; radii of 6, 10, 16 and a pill.
Durations of 120 ms (a press), 240 ms (a sheet or a change of page), 600 ms (a state of the wave) and 800 ms (the wave's slowest change), all on one easing, `cubic-bezier(0.22, 1, 0.36, 1)`.
Only `transform` and `opacity` animate; under `prefers-reduced-motion` (the system's reduce-motion setting on the phone) a change is instant.
Things arrive: a card or a chat message rises 6 px as it fades in from 40% (`ps-rise`, `Rise`), so a still frame still shows everything.
A button gives way to a press (scale 0.97); the Live button breathes, a ring in `accentFillEnd` that widens and fades every 2.8 s.

## Structure

On the phone since A29: the chat is home, with a drawer for Today, Knowledge, Documents, Connections and Settings, and voice as Live over the chat ([report 39](../research/39-chat-app-layout.md)).
On the web since 2026-11-03, the same: the chat is home (`/`), and Chat, Today and Knowledge, with Settings as the account row at the bottom, are a drawer from the Menu button on a narrow page and a sidebar that stays on a screen 960 px or wider, with the keys 1 to 3 to move between them.
The voice home (`/live`) opens only from the Live button, the composer's last button while nothing is typed (Send once something is).
Every journey is tested at 400 px and on a desktop before it ships.
