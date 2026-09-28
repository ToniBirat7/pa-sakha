import { Button, Card, FactRow } from '@pa-sakha/ui'
import { useCallback, useEffect, useState } from 'react'
import { api, errorText, must, type Schemas } from '../api'

type Fact = Schemas['FactView']
type Knowledge = Schemas['KnowledgeOut']
type Why = Schemas['Why']
type Audit = Schemas['AuditOut']
type PageOut = Schemas['PageOut']

const day = (at: string) =>
  new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' }).format(new Date(at))
const CHANGE: Record<string, string> = {
  add: 'Learned',
  reinforce: 'Heard again',
  supersede: 'Replaced by a newer value',
  confirm: 'Confirmed',
}
const title = (domain: string) =>
  domain.charAt(0).toUpperCase() + domain.slice(1).replaceAll('_', ' ')

export function Memory() {
  const [known, setKnown] = useState<Knowledge | null>(null)
  const [audit, setAudit] = useState<Audit[]>([])
  const [pages, setPages] = useState<PageOut[]>([])
  const [why, setWhy] = useState<Why | null>(null)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  const load = useCallback(async () => {
    try {
      const [memory, did, compiled] = await Promise.all([
        must(api.GET('/v1/memory')),
        must(api.GET('/v1/audit')),
        must(api.GET('/v1/memory/pages')),
      ])
      setKnown(memory)
      setAudit(did)
      setPages(compiled)
    } catch (e) {
      setError(errorText(e))
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  const run = async (work: () => Promise<unknown>, done: string) => {
    setError('')
    try {
      await work()
      setNotice(done)
      await load()
    } catch (e) {
      setError(errorText(e))
    }
  }

  const row = (fact: Fact) => {
    const params = { path: { fact_id: fact.id } }
    return (
      <FactRow
        key={fact.id}
        subject={fact.subject}
        predicate={fact.predicate}
        value={fact.value}
        status={fact.status}
        sensitive={fact.sensitivity === 'high'}
        onWhy={() =>
          void must(api.GET('/v1/memory/facts/{fact_id}/why', { params }))
            .then(setWhy)
            .catch((e: unknown) => setError(errorText(e)))
        }
        onCorrect={(value) =>
          void run(
            () => must(api.PATCH('/v1/memory/facts/{fact_id}', { params, body: { value } })),
            'Corrected.',
          )
        }
        onDelete={() =>
          void run(() => {
            if (why?.fact.id === fact.id) setWhy(null)
            return must(api.DELETE('/v1/memory/facts/{fact_id}', { params }))
          }, 'Deleted. Sakha no longer knows that.')
        }
        {...(fact.status === 'pending'
          ? {
              onConfirm: () =>
                void run(
                  () => must(api.POST('/v1/memory/facts/{fact_id}/confirm', { params })),
                  'Confirmed.',
                ),
            }
          : {})}
      />
    )
  }

  return (
    <>
      <h1 className="app-title">What Sakha knows</h1>
      <p className="ps-muted">
        Everything Sakha remembers about you. Correct it, delete it, or see where it came from.
      </p>
      {error ? (
        <p role="alert" className="app-error">
          {error}
        </p>
      ) : null}
      {notice ? <p role="status">{notice}</p> : null}
      {known === null && !error ? <p className="ps-muted">Loading</p> : null}
      {why ? (
        <Card
          title="Why Sakha knows this"
          tone="accent"
          label="Why Sakha knows this"
          actions={
            <Button variant="secondary" onClick={() => setWhy(null)}>
              Close
            </Button>
          }
        >
          <p>
            <strong>
              {why.fact.subject}, {why.fact.predicate}: {why.fact.value}
            </strong>
          </p>
          {why.sources.map((s) => (
            <blockquote key={s.event_id} className="app-quote">
              <p>{s.text}</p>
              <p className="ps-muted ps-small">
                You said this on {day(s.occurred_at)} ({s.source})
              </p>
            </blockquote>
          ))}
          {why.sources.length ? null : (
            <p className="ps-muted ps-small">You told Sakha this directly.</p>
          )}
          {why.history.map((h) => (
            <p key={h.version} className="ps-muted ps-small">
              {day(h.at)}: {CHANGE[h.change] ?? h.change}{' '}
              {h.actor === 'user' ? 'from you' : 'by Sakha'}
            </p>
          ))}
        </Card>
      ) : null}
      {known?.to_confirm.length ? (
        <Card title="Is this right?" tone="warning" label="To confirm">
          <ul className="ps-list">{known.to_confirm.map(row)}</ul>
        </Card>
      ) : null}
      {known?.groups.map((group) => (
        <Card key={group.domain} title={title(group.domain)} label={title(group.domain)}>
          <ul className="ps-list">{group.facts.map(row)}</ul>
        </Card>
      ))}
      {known && !known.groups.length && !known.to_confirm.length ? (
        <p className="ps-muted">Sakha doesn't know anything about you yet.</p>
      ) : null}
      {known === null ? null : (
        <>
          <Card title="What Sakha did" label="What Sakha did">
            {audit.length ? (
              <ul className="ps-list">
                {audit.map((a) => (
                  <li key={`${a.at}-${a.tool}`} className="ps-item">
                    <span>{a.tool.replaceAll('_', ' ')}</span>
                    <span className="ps-muted ps-small">
                      {a.outcome}, {day(a.at)}
                    </span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="ps-muted">No actions yet.</p>
            )}
          </Card>
          <Card title="Your pages" label="Your pages">
            <p className="ps-muted">
              What Sakha knows, written up as pages it reads before it answers. They are rebuilt
              from the facts above, so a correction or delete shows here at once.
            </p>
            {pages.map((page) => (
              <details key={page.path} className="app-page">
                <summary>{page.path}</summary>
                <pre>{page.markdown}</pre>
              </details>
            ))}
          </Card>
          <Card title="Take your data" label="Export">
            <p>Download everything Sakha holds about you.</p>
            <div className="ps-card-actions">
              <a
                className="ps-button ps-button-secondary app-link-button"
                href="/v1/export"
                download
              >
                JSON
              </a>
              <a
                className="ps-button ps-button-secondary app-link-button"
                href="/v1/export?format=markdown"
                download="sakha-export.md"
              >
                Markdown
              </a>
            </div>
          </Card>
        </>
      )}
    </>
  )
}
