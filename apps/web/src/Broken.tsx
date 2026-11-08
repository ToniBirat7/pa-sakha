import { Button } from '@pa-sakha/ui'
import { Component, type ReactNode } from 'react'

/** Whatever breaks while the app is drawn shows this, never a blank page. */
export class Broken extends Component<{ children: ReactNode }, { broken: boolean }> {
  override state = { broken: false }

  static getDerivedStateFromError(): { broken: boolean } {
    return { broken: true }
  }

  override render() {
    if (!this.state.broken) return this.props.children
    return (
      <main className="broken">
        <h1>This page stopped working.</h1>
        <p>What you already sent is kept.</p>
        <Button onClick={() => window.location.reload()}>Open it again</Button>
      </main>
    )
  }
}
