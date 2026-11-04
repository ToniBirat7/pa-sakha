import { type Block, type Inline, readReply } from '@pa-sakha/ts-core'
import { Fragment, memo, type ReactNode, useEffect, useMemo, useRef, useState } from 'react'
import { useReturnFocus } from './focus'

/** A reply drawn from Sakha's own tree (report 44): headings, lists, quotes, tables, code and
 * links, and never a picture or HTML. A tapped link goes to `onLink`, which shows the page's one
 * `LinkSheet`: a reply being written is replaced when it is stored, and a sheet of its own
 * would close with it. */
export function ReplyText({
  text,
  final = true,
  onLink,
}: {
  text: string
  final?: boolean
  onLink: (href: string) => void
}) {
  const blocks = useMemo(() => readReply(text, final), [text, final])
  return (
    <div className="reply">
      {blocks.map((block, i) => (
        // A finished block keeps its place and its source, so it is not drawn again.
        // biome-ignore lint/suspicious/noArrayIndexKey: blocks only grow at the end
        <Drawn key={i} block={block} onLink={onLink} />
      ))}
    </div>
  )
}

type OnLink = (href: string) => void

const Drawn = memo(
  function Drawn({ block, onLink }: { block: Block; onLink: OnLink }) {
    return <BlockView block={block} onLink={onLink} />
  },
  (a, b) => a.block.source === b.block.source && a.block.type === b.block.type,
)

function BlockView({ block, onLink }: { block: Block; onLink: OnLink }): ReactNode {
  const lang = block.deva ? 'und-Deva' : undefined
  switch (block.type) {
    case 'paragraph':
      return <p lang={lang}>{inlines(block.children, onLink)}</p>
    case 'heading': {
      // Under the page's h1: a reply's own headings start at h2.
      const Tag = block.level === 1 ? 'h2' : block.level === 2 ? 'h3' : 'h4'
      return (
        <Tag className="reply-heading" lang={lang}>
          {inlines(block.children, onLink)}
        </Tag>
      )
    }
    case 'list': {
      const items = block.items.map((item, i) => (
        // biome-ignore lint/suspicious/noArrayIndexKey: a list's items have no other identity
        <li key={i}>
          {item.map((b, j) => (
            // biome-ignore lint/suspicious/noArrayIndexKey: as above
            <BlockView key={j} block={b} onLink={onLink} />
          ))}
        </li>
      ))
      return block.ordered ? (
        <ol lang={lang} start={block.start}>
          {items}
        </ol>
      ) : (
        <ul lang={lang}>{items}</ul>
      )
    }
    case 'quote':
      return (
        <blockquote lang={lang}>
          {block.children.map((b, i) => (
            // biome-ignore lint/suspicious/noArrayIndexKey: as above
            <BlockView key={i} block={b} onLink={onLink} />
          ))}
        </blockquote>
      )
    case 'code':
      return <CodeBlock language={block.language} text={block.text} />
    case 'table':
      return (
        // biome-ignore lint/a11y/noNoninteractiveTabindex: a wide table scrolls by keyboard too
        <section className="reply-table" aria-label="Table" tabIndex={0}>
          <table lang={lang}>
            <thead>
              <tr>
                {block.header.map((cell, i) => (
                  // biome-ignore lint/suspicious/noArrayIndexKey: columns have no other identity
                  <th key={i} style={{ textAlign: block.align[i] ?? undefined }}>
                    {inlines(cell, onLink)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {block.rows.map((row, r) => (
                // biome-ignore lint/suspicious/noArrayIndexKey: rows have no other identity
                <tr key={r}>
                  {row.map((cell, i) => (
                    // biome-ignore lint/suspicious/noArrayIndexKey: as above
                    <td key={i} style={{ textAlign: block.align[i] ?? undefined }}>
                      {inlines(cell, onLink)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )
    case 'rule':
      return <hr />
  }
}

function inlines(children: Inline[], onLink: OnLink): ReactNode {
  return children.map((child, i) => (
    // biome-ignore lint/suspicious/noArrayIndexKey: inline runs have no other identity
    <Fragment key={i}>{inline(child, onLink)}</Fragment>
  ))
}

function inline(child: Inline, onLink: OnLink): ReactNode {
  switch (child.type) {
    case 'text':
      return child.text
    case 'strong':
      return <strong>{inlines(child.children, onLink)}</strong>
    case 'emphasis':
      return <em>{inlines(child.children, onLink)}</em>
    case 'delete':
      return <del>{inlines(child.children, onLink)}</del>
    case 'code':
      return <code>{child.text}</code>
    case 'break':
      return <br />
    case 'link':
      return (
        <a
          href={child.href}
          className="app-link"
          rel="noopener noreferrer"
          target="_blank"
          onClick={(event) => {
            event.preventDefault()
            onLink(child.href)
          }}
        >
          {inlines(child.children, onLink)}
          <span className="reply-host"> ({child.host})</span>
        </a>
      )
  }
}

// "Copied" for a moment, said by a screen reader (the live span), then "Copy" again.
const COPIED_MS = 2000

function useCopy(): [boolean, (text: string) => void] {
  const [copied, setCopied] = useState(false)
  const timer = useRef(0)
  useEffect(() => () => window.clearTimeout(timer.current), [])
  const copy = (text: string) =>
    void navigator.clipboard?.writeText(text).then(
      () => {
        setCopied(true)
        window.clearTimeout(timer.current)
        timer.current = window.setTimeout(() => setCopied(false), COPIED_MS)
      },
      () => setCopied(false),
    )
  return [copied, copy]
}

function CodeBlock({ language, text }: { language: string; text: string }) {
  const [copied, copy] = useCopy()
  return (
    <figure className="reply-code">
      <figcaption>
        <span>{language || 'Code'}</span>
        <button
          type="button"
          className="ps-button ps-button-secondary reply-copy"
          onClick={() => copy(text)}
        >
          <span aria-live="polite">{copied ? 'Copied' : 'Copy'}</span>
        </button>
      </figcaption>
      <pre>
        <code>{text}</code>
      </pre>
    </figure>
  )
}

/** Where a link goes, in full, before anything opens: Open or Copy, or Escape to stay. */
export function LinkSheet({ href, onClose }: { href: string; onClose: () => void }) {
  const open = useRef<HTMLButtonElement>(null)
  const [copied, copy] = useCopy()
  useReturnFocus()
  useEffect(() => open.current?.focus(), [])
  return (
    <div className="report-backdrop">
      <section
        role="dialog"
        aria-modal="true"
        aria-labelledby="link-title"
        className="report-sheet"
        onKeyDown={(event) => {
          if (event.key === 'Escape') onClose()
          if (event.key !== 'Tab') return
          const buttons = event.currentTarget.querySelectorAll<HTMLElement>('button')
          const first = buttons[0]
          const last = buttons[buttons.length - 1]
          if (event.shiftKey && document.activeElement === first) {
            event.preventDefault()
            last?.focus()
          } else if (!event.shiftKey && document.activeElement === last) {
            event.preventDefault()
            first?.focus()
          }
        }}
      >
        <h2 id="link-title">Open this link?</h2>
        <p className="reply-address">{href}</p>
        <div className="report-buttons">
          <button type="button" className="ps-button ps-button-secondary" onClick={onClose}>
            Stay here
          </button>
          <button
            type="button"
            className="ps-button ps-button-secondary"
            onClick={() => copy(href)}
          >
            <span aria-live="polite">{copied ? 'Copied' : 'Copy'}</span>
          </button>
          <button
            ref={open}
            type="button"
            className="ps-button ps-button-primary"
            onClick={() => {
              window.open(href, '_blank', 'noopener,noreferrer')
              onClose()
            }}
          >
            Open
          </button>
        </div>
      </section>
    </div>
  )
}
