import { LEGAL_PAGES, legalPath } from '@pa-sakha/ts-core'

/** The privacy policy and terms the API serves (ADR 0039), opened beside the app. */
export function LegalLinks() {
  return (
    <p className="app-legal">
      {LEGAL_PAGES.map((page) => (
        <a key={page.name} href={legalPath(page.name)} target="_blank" rel="noreferrer">
          {page.label}
        </a>
      ))}
    </p>
  )
}
