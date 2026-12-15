import { useEffect, useRef } from 'react'
import { Icon } from './Icons'

export default function Composer({
  value,
  onChange,
  onSend,
  onStop,
  onClear,
  busy,
  scope,
  onScope,
  documents,
  status,
  focusToken,
}) {
  const input = useRef(null)

  useEffect(() => {
    if (focusToken) input.current?.focus()
  }, [focusToken])

  const onKeyDown = (event) => {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault()
      onSend(value)
    }
  }

  return (
    <div className="composerwrap">
      <div className="scoperow">
        <div className="scopewrap">
          <span className="scopeicon" aria-hidden="true">
            <Icon name="documents" size={13} />
          </span>
          <select
            className="scope"
            value={scope}
            onChange={(event) => onScope(event.target.value)}
            disabled={busy}
            title="Limit the question to one PDF"
            aria-label="Document scope"
          >
            <option value="">All documents</option>
            {documents.map((doc) => (
              <option key={doc.id} value={doc.id}>
                {doc.id}
              </option>
            ))}
          </select>
        </div>
      </div>

      <div className="composer" data-title="ask">
        <span className="composerlead" aria-hidden="true">
          $
        </span>

        <input
          ref={input}
          className="prompt"
          type="text"
          placeholder="Ask anything about your PDFs…"
          value={value}
          onChange={(event) => onChange(event.target.value)}
          onKeyDown={onKeyDown}
          disabled={busy}
          aria-label="Question"
        />

        {busy ? (
          <button
            type="button"
            className="send stop"
            onClick={onStop}
            title="Stop the answer (Esc)"
            aria-label="Stop the answer"
          >
            <Icon name="stop" size={14} />
          </button>
        ) : (
          <button
            type="button"
            className="send"
            onClick={() => onSend(value)}
            disabled={!value.trim()}
            title="Ask (Enter)"
            aria-label="Ask"
          >
            <Icon name="send" size={17} />
          </button>
        )}
      </div>

      <div className="statusrow">
        <span className={`status${status.tone === 'error' ? ' error' : ''}`}>{status.text}</span>
        <span className="statusright">
          <span className="hint">{status.hint}</span>
          <button type="button" className="clearbtn" onClick={onClear} disabled={busy}>
            Clear
          </button>
        </span>
      </div>
    </div>
  )
}
