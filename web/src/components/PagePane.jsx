import { useEffect, useState } from 'react'
import { Icon } from './Icons'

export default function PagePane({ page }) {
  return (
    <aside className="pane" aria-label="Cited page">
      <div className="panehead">
        <div className="paneheadtext">
          <h2>Cited page</h2>
          <span>{page ? 'Click the page to open it larger' : 'The passage behind the answer'}</span>
        </div>
        {page ? (
          <span className="panechip" title={`${page.doc} page ${page.page}`}>
            {page.doc} · p{page.page}
          </span>
        ) : (
          <span className="panechip quiet">No page selected</span>
        )}
      </div>

      <div className="panebody">
        {page ? <PageImage key={`${page.doc}-${page.page}`} page={page} /> : <PaneEmpty />}
      </div>
    </aside>
  )
}

function PageImage({ page }) {
  const [state, setState] = useState('loading')
  const [open, setOpen] = useState(false)
  const src = `/api/page?doc=${encodeURIComponent(page.doc)}&page=${page.page}`

  useEffect(() => {
    if (!open) return undefined
    const onKey = (event) => {
      if (event.key === 'Escape') setOpen(false)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open])

  return (
    <>
      {state === 'loading' && <div className="pageload">Rendering page…</div>}
      {state === 'error' && <div className="pageload error">This page could not be rendered.</div>}

      <button
        type="button"
        className="pagebutton"
        onClick={() => setOpen(true)}
        disabled={state !== 'ready'}
        title="Open this page larger"
        aria-label={`Open ${page.doc} page ${page.page} larger`}
      >
        <img
          className={`pageimg${state === 'ready' ? ' ready' : ''}`}
          src={src}
          alt={`${page.doc} page ${page.page}`}
          onLoad={() => setState('ready')}
          onError={() => setState('error')}
        />
      </button>

      {open && (
        <div
          className="lightbox"
          role="dialog"
          aria-modal="true"
          aria-label={`${page.doc} page ${page.page}`}
          onClick={() => setOpen(false)}
        >
          <button
            type="button"
            className="lightboxclose"
            onClick={() => setOpen(false)}
            aria-label="Close the enlarged page"
            autoFocus
          >
            <Icon name="close" size={18} />
          </button>
          <img
            className="lightboximg"
            src={src}
            alt={`${page.doc} page ${page.page}`}
            onClick={(event) => event.stopPropagation()}
          />
        </div>
      )}
    </>
  )
}

function PaneEmpty() {
  return (
    <div className="paneempty">
      <span className="paneemptytile">
        <Icon name="page" size={26} />
      </span>
      <p>Cited pages appear here.</p>
      <span>Click a source row or a [n] marker to open its page.</span>
    </div>
  )
}
