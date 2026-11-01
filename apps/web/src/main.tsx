import '@fontsource-variable/anek-latin'
import '@fontsource-variable/anek-devanagari'
import '@fontsource-variable/jetbrains-mono'
import '@pa-sakha/ui/styles.css'
import './app.css'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { App } from './App'
import { applyPalette, applyTheme, savedPalette, savedTheme } from './theme'

applyPalette(savedPalette())
applyTheme(savedTheme())

const root = document.getElementById('root')
if (root) {
  createRoot(root).render(
    <StrictMode>
      <App />
    </StrictMode>,
  )
}
