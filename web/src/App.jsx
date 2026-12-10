import { useCallback, useEffect, useRef, useState } from 'react'
import { streamAsk } from './api'
import Nav from './components/Nav'
import EmptyState from './components/EmptyState'
import Conversation from './components/Conversation'
import Composer from './components/Composer'
import PagePane from './components/PagePane'
import Placeholder from './components/Placeholder'

const IDLE = { text: 'Ready.', hint: 'on-device · Ollama', tone: 'idle' }

function hintFor(scope) {
  return scope ? `scope · ${scope}` : 'all documents'
}

function newSessionId() {
  return crypto.randomUUID()
}

export default function App() {
  const [route, setRoute] = useState('ask')
  const [documents, setDocuments] = useState([])
  const [suggestions, setSuggestions] = useState([])
  const [scope, setScope] = useState('')
  const [draft, setDraft] = useState('')
  const [turns, setTurns] = useState([])
  const [page, setPage] = useState(null)
  const [busy, setBusy] = useState(false)
  const [status, setStatus] = useState(IDLE)
  const [bootError, setBootError] = useState(null)
  const [focusToken, setFocusToken] = useState(0)
  const [now, setNow] = useState(0)

  const session = useRef(newSessionId())
  const startedAt = useRef(0)
  const scroller = useRef(null)
  const stick = useRef(true)

  // -- load what the index holds ------------------------------------------

  useEffect(() => {
    let alive = true

    fetch('/api/documents')
      .then((response) => {
        if (!response.ok) throw new Error(`/api/documents returned ${response.status}`)
        return response.json()
      })
      .then((docs) => {
        if (alive) setDocuments(docs)
      })
      .catch((error) => {
        if (alive) setBootError(String(error.message || error))
      })

    fetch('/api/suggestions')
      .then((response) => (response.ok ? response.json() : []))
      .then((items) => {
        if (alive) setSuggestions(items)
      })
      .catch(() => {})

    return () => {
      alive = false
    }
  }, [])

  // A half-second tick while a question runs, so the elapsed counter moves
  // even when the model pauses between pieces.
  useEffect(() => {
    if (!busy) return undefined
    const timer = setInterval(() => setNow(Date.now()), 500)
    return () => clearInterval(timer)
  }, [busy])

  useEffect(() => {
    if (route !== 'ask' || !stick.current) return
    const element = scroller.current
    if (element) element.scrollTop = element.scrollHeight
  }, [turns, route])

  const onScroll = () => {
    const element = scroller.current
    if (!element) return
    stick.current =
      element.scrollHeight - element.scrollTop - element.clientHeight < 80
  }

  // -- asking --------------------------------------------------------------

  const ask = useCallback(
    async (question) => {
      const text = question.trim()
      if (!text || busy) return

      const id = newSessionId()
      const started = performance.now()

      setDraft('')
      setBusy(true)
      setRoute('ask')
      setStatus({ text: 'Streaming…', hint: hintFor(scope), tone: 'idle' })
      setTurns((previous) => [
        ...previous,
        {
          id,
          question: text,
          text: '',
          sources: [],
          model: null,
          streaming: true,
          error: null,
        },
      ])
      startedAt.current = started
      setNow(started)
      stick.current = true

      const update = (change) =>
        setTurns((previous) =>
          previous.map((turn) => (turn.id === id ? change(turn) : turn)),
        )

      try {
        await streamAsk(
          { question: text, doc: scope || null, session: session.current },
          (event) => {
            if (event.type === 'piece') {
              update((turn) => ({ ...turn, text: turn.text + event.text }))
              return
            }

            if (event.type === 'answer') {
              const seconds = (performance.now() - started) / 1000
              const count = event.sources?.length ?? 0
              update((turn) => ({
                ...turn,
                text: event.text || turn.text,
                model: event.model,
                sources: event.sources ?? [],
                streaming: false,
              }))
              setPage(
                count > 0
                  ? { doc: event.sources[0].doc_id, page: event.sources[0].page }
                  : null,
              )
              setStatus({
                text: `${event.model} · ${seconds.toFixed(1)} s · ${count === 0 ? 'no sources' : `${count} source${count === 1 ? '' : 's'}`}`,
                hint: hintFor(scope),
                tone: 'ok',
              })
              return
            }

            if (event.type === 'page') {
              update((turn) => ({
                ...turn,
                sources: turn.sources.map((source) =>
                  source.doc_id === event.doc_id && source.page === event.page
                    ? { ...source, rendered: true }
                    : source,
                ),
              }))
              return
            }

            if (event.type === 'error') {
              update((turn) => ({
                ...turn,
                streaming: false,
                error: event.message || 'the question failed',
              }))
              setStatus({ text: 'The question failed.', hint: hintFor(scope), tone: 'error' })
            }
          },
        )
      } catch (error) {
        update((turn) => ({
          ...turn,
          streaming: false,
          error: String(error.message || error),
        }))
        setStatus({ text: 'The API did not answer.', hint: hintFor(scope), tone: 'error' })
      } finally {
        setBusy(false)
      }
    },
    [busy, scope],
  )

  // -- the rest of the shell ----------------------------------------------

  const clear = () => {
    if (busy) return
    session.current = newSessionId()
    setTurns([])
    setPage(null)
    setDraft('')
    setStatus({ ...IDLE, text: 'New conversation.' })
  }

  const pickSuggestion = (suggestion) => {
    setScope(suggestion.doc_id)
    setDraft(suggestion.question)
    setRoute('ask')
    setFocusToken((token) => token + 1)
  }

  const streamingStatus = busy
    ? {
        text: `Streaming… ${((now - startedAt.current) / 1000).toFixed(1)} s`,
        hint: hintFor(scope),
        tone: 'idle',
      }
    : status

  return (
    <div className="app">
      <Nav route={route} onRoute={setRoute} />

      <main className="main">
        <div className="scroll" ref={scroller} onScroll={onScroll}>
          {route === 'ask' &&
            (turns.length === 0 ? (
              <EmptyState
                documents={documents}
                suggestions={suggestions}
                onSuggestion={pickSuggestion}
                error={bootError}
              />
            ) : (
              <Conversation turns={turns} page={page} onCite={setPage} />
            ))}

          {route === 'documents' && (
            <Placeholder title="Documents" week="week 4">
              <p>
                This page will list every indexed PDF with its page count, import one from disk
                and remove one. Today the library lives on the command line:
              </p>
              <pre>
                <code>python -m src.library add notes.pdf{'\n'}python -m src.library list</code>
              </pre>
              <p className="muted">
                The index currently holds {documents.length}{' '}
                {documents.length === 1 ? 'document' : 'documents'}.
              </p>
            </Placeholder>
          )}

          {route === 'history' && (
            <Placeholder title="History" week="week 4">
              <p>
                Conversations are not saved yet. <strong>Clear</strong> starts a new session and
                drops the follow-up context, the same as the terminal's <code>/exit</code>.
              </p>
              <p className="muted">
                Saved conversations and reopening an old one land with the Documents and Settings
                pages in week 4.
              </p>
            </Placeholder>
          )}

          {route === 'settings' && (
            <Placeholder title="Settings" week="week 4">
              <p>
                Both models run on this machine through Ollama:{' '}
                <code>nomic-embed-text</code> for search and <code>qwen3.5:4b</code> for answers.
                Nothing is sent to a cloud API.
              </p>
              <p className="muted">
                The week-4 page adds a model picker and a <strong>Test</strong> button that asks
                Ollama for one token, so a stopped daemon is visible before the first question.
              </p>
            </Placeholder>
          )}
        </div>

        {route === 'ask' && (
          <Composer
            value={draft}
            onChange={setDraft}
            onSend={ask}
            onClear={clear}
            busy={busy}
            scope={scope}
            onScope={setScope}
            documents={documents}
            status={streamingStatus}
            focusToken={focusToken}
          />
        )}
      </main>

      <PagePane page={page} />
    </div>
  )
}
