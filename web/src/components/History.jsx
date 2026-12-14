// History: conversations saved in this browser since the page opened.
//
// Rows reuse the Documents styles (icon, title, one metadata line, one action),
// so the page looks like the rest of the window without a second row design.
import { Icon } from './Icons'

function when(at) {
  if (!at) return 'unknown time'
  const date = new Date(at)
  const today = new Date()
  const sameDay =
    date.getFullYear() === today.getFullYear() &&
    date.getMonth() === today.getMonth() &&
    date.getDate() === today.getDate()
  return sameDay
    ? date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
    : date.toLocaleDateString([], { day: '2-digit', month: 'short' })
}

function describe(entry) {
  const turns = entry.turns.length
  const sources = entry.turns.reduce((total, turn) => total + turn.sources.length, 0)
  const scope = entry.scope || 'all documents'
  return `${turns} ${turns === 1 ? 'turn' : 'turns'} · ${sources} ${
    sources === 1 ? 'source' : 'sources'
  } · ${scope} · ${when(entry.at)}`
}

export default function History({ items, onOpen, onDelete, onClear }) {
  return (
    <div className="docspage">
      <header className="docshead">
        <div>
          <h1>History</h1>
          <p>
            Every conversation is saved here when its answer arrives, so a question can be
            reopened after <strong>New chat</strong> or a reload. The list is capped at the last
            20 conversations.
          </p>
        </div>
        {items.length > 0 && (
          <button type="button" className="clearbtn" onClick={onClear}>
            Clear all
          </button>
        )}
      </header>

      <section className="docsection">
        <div className="docsectionhead">
          <h2>Saved conversations</h2>
          <span>{items.length}</span>
        </div>

        {items.length === 0 ? (
          <p className="docnone">
            Nothing saved yet. Ask a question and its answer will be listed here.
          </p>
        ) : (
          <div className="docrows">
            {items.map((entry) => (
              <div className="docrow" key={entry.id}>
                <span className="docrowicon">
                  <Icon name="history" size={15} />
                </span>
                <span className="docrowtext">
                  <strong>{entry.turns[0].question}</strong>
                  <span>{describe(entry)}</span>
                </span>
                <button type="button" className="askdoc" onClick={() => onOpen(entry)}>
                  Open
                  <Icon name="arrow" size={13} />
                </button>
                <button
                  type="button"
                  className="removedoc"
                  onClick={() => onDelete(entry)}
                  title="Delete this conversation"
                  aria-label={`Delete the conversation starting ${entry.turns[0].question}`}
                >
                  <Icon name="close" size={14} />
                </button>
              </div>
            ))}
          </div>
        )}
      </section>

      <p className="settingshint">
        Stored in this browser on this machine, not on a server. Clearing site data for the app
        removes the list; the bundled demo library and your uploads are untouched.
      </p>
    </div>
  )
}
