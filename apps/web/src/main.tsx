import '@fontsource-variable/anek-latin'
import '@fontsource-variable/anek-devanagari'
import '@fontsource-variable/jetbrains-mono'
import '@pa-sakha/ui/styles.css'
import './app.css'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { App } from './App'
import { Broken } from './Broken'
import { applyPalette, applyTheme, savedPalette, savedTheme, syncThemeColor } from './theme'

applyPalette(savedPalette())
applyTheme(savedTheme())
// "System" follows the device's light and dark, and the browser's bar with it.
window.matchMedia?.('(prefers-color-scheme: dark)').addEventListener?.('change', syncThemeColor)

const root = document.getElementById('root')
if (root) {
  createRoot(root).render(
    <StrictMode>
      <Broken>
        <App />
      </Broken>
    </StrictMode>,
  )
}
