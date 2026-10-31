import '@fontsource-variable/anek-latin'
import '@fontsource-variable/anek-devanagari'
import '@fontsource-variable/jetbrains-mono'
import '@pa-sakha/ui/styles.css'
import './app.css'
import { themeCss } from '@pa-sakha/ui'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { App } from './App'
import { applyTheme, savedTheme } from './theme'

const style = document.createElement('style')
style.textContent = themeCss()
document.head.append(style)
applyTheme(savedTheme())

const root = document.getElementById('root')
if (root) {
  createRoot(root).render(
    <StrictMode>
      <App />
    </StrictMode>,
  )
}
