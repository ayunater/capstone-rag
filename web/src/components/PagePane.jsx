import { useState } from 'react'
import { Icon } from './Icons'

export default function PagePane({ page }) {
  return (
    <aside className="pane" aria-label="Cited page">
      <div className="panehead">
        <h2>Cited page</h2>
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

  return (
    <>
      {state === 'loading' && <div className="pageload">Rendering page…</div>}
      {state === 'error' && <div className="pageload error">This page could not be rendered.</div>}
      <img
        className={`pageimg${state === 'ready' ? ' ready' : ''}`}
        src={`/api/page?doc=${encodeURIComponent(page.doc)}&page=${page.page}`}
        alt={`${page.doc} page ${page.page}`}
        onLoad={() => setState('ready')}
        onError={() => setState('error')}
      />
    </>
  )
}

function PaneEmpty() {
  return (
    <div className="paneempty">
      <Icon name="page" size={30} />
      <p>Cited pages appear here.</p>
      <span>Click a source row or a [n] marker to open its page.</span>
    </div>
  )
}
