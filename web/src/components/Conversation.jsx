import { useState } from 'react'

export default function Conversation({ turns, page, onCite }) {
  return (
    <div className="convo">
      {turns.map((turn) => (
        <article className="turn" key={turn.id}>
          <div className="ask">
            <span className="who">You</span>
            <p>{turn.question}</p>
          </div>

          <div className="answer">
            <span className="who model">
              {turn.streaming && <span className="pulse" />}
              Assistant{turn.model ? ` · ${turn.model}` : ''}
            </span>

            {turn.text ? (
              <AnswerText text={turn.text} sources={turn.sources} onCite={onCite} streaming={turn.streaming} />
            ) : (
              !turn.error && (
                <div className="ansbody">
                  <p className="thinking">Thinking…</p>
                </div>
              )
            )}

            {turn.error && <div className="errorbox">{turn.error}</div>}

            {turn.sources.length > 0 && (
              <SourceRows sources={turn.sources} page={page} onCite={onCite} />
            )}
          </div>
        </article>
      ))}
    </div>
  )
}

function AnswerText({ text, sources, onCite, streaming }) {
  const byMarker = new Map(sources.map((source) => [source.marker, source]))
  const paragraphs = text.split(/\n{2,}/)

  return (
    <div className="ansbody">
      {paragraphs.map((paragraph, index) => (
        <p key={index}>
          {paragraph.split(/(\[\d+\])/g).map((part, partIndex) => {
            const match = part.match(/^\[(\d+)\]$/)
            if (!match) return part
            const source = byMarker.get(Number(match[1]))
            if (!source) return part
            return (
              <button
                key={partIndex}
                type="button"
                className="cite"
                onClick={() => onCite(source)}
                title={`${source.doc_id} page ${source.page}`}
              >
                {match[1]}
              </button>
            )
          })}
          {streaming && index === paragraphs.length - 1 && <span className="caret" />}
        </p>
      ))}
    </div>
  )
}

function SourceRows({ sources, page, onCite }) {
  return (
    <div className="sourcesblock">
      <div className="sourceshead">
        <span>Sources</span>
        <span className="sourcescount">{sources.length}</span>
      </div>

      {sources.map((source) => {
        const selected = page && page.doc === source.doc_id && page.page === source.page
        return (
          <button
            key={source.marker}
            type="button"
            className={`sourcerow${selected ? ' selected' : ''}`}
            onClick={() => onCite(source)}
            aria-pressed={selected || false}
          >
            <span className="marker">{source.marker}</span>
            <span className="srcdoc">{source.doc_id}</span>
            <span className="pagepill">p{source.page}</span>
            <span className="pillslot">
              {source.rendered && <span className="tagpill image">image</span>}
            </span>
            <Thumb src={source.thumb} alt={`${source.doc_id} page ${source.page}`} />
          </button>
        )
      })}
    </div>
  )
}

function Thumb({ src, alt }) {
  const [state, setState] = useState('loading')

  if (state === 'error') {
    return <span className="thumb ph">PDF</span>
  }

  return (
    <span className="thumbwrap">
      {state === 'loading' && <span className="thumbshim" />}
      <img
        className={`thumb${state === 'ready' ? ' ready' : ''}`}
        src={src}
        alt={alt}
        loading="lazy"
        onLoad={() => setState('ready')}
        onError={() => setState('error')}
      />
    </span>
  )
}
