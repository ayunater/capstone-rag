import { useCallback, useEffect, useRef, useState } from 'react'
import { removePdf, streamAsk, uploadPdf } from './api'
import Nav from './components/Nav'
import EmptyState from './components/EmptyState'
import Conversation from './components/Conversation'
import Composer from './components/Composer'
import PagePane from './components/PagePane'
import Documents from './components/Documents'
import Placeholder from './components/Placeholder'

const IDLE = { text: 'Ready.', hint: 'on-device · Ollama', tone: 'idle' }

function hintFor(scope) {
  return scope ? `scope · ${scope}` : 'all documents'
}

function newSessionId() {
  return crypto.randomUUID()
}

async function fetchDocuments() {
  const response = await fetch('/api/documents')
  if (!response.ok) throw new Error(`/api/documents returned ${response.status}`)
  return response.json()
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
  const [uploading, setUploading] = useState(false)
  const [uploadError, setUploadError] = useState(null)
  const [removing, setRemoving] = useState('')

  const session = useRef(newSessionId())
  const startedAt = useRef(0)
  const scroller = useRef(null)
  const stick = useRef(true)
  const filePicker = useRef(null)

  // -- load what the index holds ------------------------------------------

  useEffect(() => {
    let alive = true

    fetchDocuments()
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

  const scopeTo = (docId) => {
    setScope(docId)
    setRoute('ask')
    setFocusToken((token) => token + 1)
  }

  const startNew = () => {
    clear()
    setRoute('ask')
  }

  // -- uploading a PDF -----------------------------------------------------

  const addPdf = useCallback(
    async (file) => {
      if (!file || uploading) return
      setUploading(true)
      setUploadError(null)
      setStatus({
        text: `Indexing ${file.name}…`,
        hint: 'chunking and embedding on this machine',
        tone: 'idle',
      })
      try {
        const added = await uploadPdf(file)
        setDocuments(await fetchDocuments())
        setScope(added.id)
        setRoute('documents')
        setStatus({
          text: `${added.id} added · ${added.pages} pages`,
          hint: `${added.chunks} chunks · demo library kept`,
          tone: 'ok',
        })
      } catch (error) {
        setUploadError(String(error.message || error))
        setRoute('documents')
        setStatus({ text: 'The PDF was not added.', hint: 'see Documents', tone: 'error' })
      } finally {
        setUploading(false)
      }
    },
    [uploading],
  )

  const choosePdf = () => {
    if (!uploading) filePicker.current?.click()
  }

  const onPicked = (event) => {
    const file = event.target.files?.[0]
    event.target.value = ''
    if (file) addPdf(file)
  }

  // Removing a PDF drops its chunks and its saved copy. Start a new chat after
  // it, because the old turns may cite a page that no longer has a file.
  const removeDocument = useCallback(
    async (docId) => {
      if (removing || uploading || busy) return
      if (!window.confirm(`Remove ${docId} from the index?`)) return
      setRemoving(docId)
      setUploadError(null)
      try {
        await removePdf(docId)
        setDocuments(await fetchDocuments())
        if (scope === docId) setScope('')
        clear()
        setRoute('documents')
        setStatus({
          text: `${docId} removed.`,
          hint: 'the demo library is unchanged',
          tone: 'ok',
        })
      } catch (error) {
        setUploadError(String(error.message || error))
        setRoute('documents')
        setStatus({ text: 'The PDF was not removed.', hint: 'see Documents', tone: 'error' })
      } finally {
        setRemoving('')
      }
    },
    [removing, uploading, busy, scope],
  )

  const streamingStatus = busy
    ? {
        text: `Streaming… ${((now - startedAt.current) / 1000).toFixed(1)} s`,
        hint: hintFor(scope),
        tone: 'idle',
      }
    : status

  return (
    <div className="app">
      <input
        ref={filePicker}
        className="filepicker"
        type="file"
        accept="application/pdf,.pdf"
        onChange={onPicked}
        hidden
      />

      <div className="shell">
        <Nav
          route={route}
          onRoute={setRoute}
          documents={documents}
          scope={scope}
          onDocument={scopeTo}
          onNew={startNew}
          onAddPdf={choosePdf}
          uploading={uploading}
        />

        <main className="main">
        <div className="scroll" ref={scroller} onScroll={onScroll}>
          {route === 'ask' &&
            (turns.length === 0 ? (
              <EmptyState
                documents={documents}
                suggestions={suggestions}
                onSuggestion={pickSuggestion}
                onAddPdf={choosePdf}
                uploading={uploading}
                error={bootError}
              />
            ) : (
              <Conversation turns={turns} page={page} onCite={setPage} />
            ))}

          {route === 'documents' && (
            <Documents
              documents={documents}
              uploading={uploading}
              removing={removing}
              error={uploadError}
              onAddPdf={choosePdf}
              onAsk={scopeTo}
              onRemove={removeDocument}
            />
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
    </div>
  )
}
