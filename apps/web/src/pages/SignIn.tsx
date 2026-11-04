import { Card } from '@pa-sakha/ui'

export function SignIn({ notice }: { notice: string }) {
  const here = window.location.pathname
  const next = here
  return (
    <>
      <h1 className="app-visually-hidden">Sign in to Sakha</h1>
      <Card title="Welcome to Sakha" tone="accent" label="Sign in">
        {notice ? <p role="status">{notice}</p> : null}
        <p>
          Tell Sakha what's on your mind. It sorts your tasks, promises and ideas, plans your
          morning, and remembers what matters to you.
        </p>
        <p className="ps-muted ps-small">Sakha is an AI assistant, not a person.</p>
        <div className="ps-card-actions">
          <a
            className="ps-button ps-button-primary app-link-button"
            href={`/v1/auth/web/login?next=${encodeURIComponent(next)}`}
          >
            Sign in
          </a>
        </div>
      </Card>
    </>
  )
}
