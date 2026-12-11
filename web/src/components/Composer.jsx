import { useEffect, useRef } from 'react'
import { Icon } from './Icons'

export default function Composer({
  value,
  onChange,
  onSend,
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
      <div className="composer">
        <div className="scopewrap">
          <span className="scopeicon" aria-hidden="true">
            <Icon name="documents" size={14} />
          </span>
          <select
            className="scope"
            value={scope}
            onChange={(event) => onScope(event.target.value)}
            disabled={busy}
            title="Limit the question to one PDF"
          >
            <option value="">All documents</option>
            {documents.map((doc) => (
              <option key={doc.id} value={doc.id}>
                {doc.id}
              </option>
            ))}
          </select>
        </div>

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

        <button
          type="button"
          className="send"
          onClick={() => onSend(value)}
          disabled={busy || !value.trim()}
          title="Ask (Enter)"
          aria-label="Ask"
        >
          <Icon name="send" size={17} />
        </button>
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
