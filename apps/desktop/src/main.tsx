import '@pa-sakha/ui/styles.css'
import './pill.css'
import { themeCss } from '@pa-sakha/ui'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { Pill } from './Pill'

const style = document.createElement('style')
style.textContent = themeCss()
document.head.append(style)

const root = document.getElementById('root')
if (root) {
  createRoot(root).render(
    <StrictMode>
      <Pill />
    </StrictMode>,
  )
}
