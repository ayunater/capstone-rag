import { Icon } from './Icons'

function uploadStage(upload) {
  if (!upload) return ''
  if (upload.state === 'sending') return 'Sending the PDF to the local API…'
  if (upload.cancelling) {
    return 'Stopping after the current chunk batch; the saved copy will be removed.'
  }
  if (upload.stage === 'embedding' && upload.total > 0) {
    return `${upload.done.toLocaleString()} of ${upload.total.toLocaleString()} chunks embedded on this machine`
  }
  return 'Reading and chunking the PDF…'
}

export default function Documents({
  documents,
  uploading,
  upload,
  removing,
  error,
  notice,
  onAddPdf,
  onCancelUpload,
  onAsk,
  onRemove,
}) {
  const demo = documents.filter((doc) => doc.demo)
  const mine = documents.filter((doc) => !doc.demo)
  const percent = upload?.total > 0 ? upload.percent : null
  const percentLabel = percent !== null ? `${percent}%` : '…'

  return (
    <div className="docspage">
      <header className="docshead">
        <div>
          <h1>Documents</h1>
          <p>
            Add a PDF of your own or ask the demo library that ships with the app. Uploads are
            indexed on this machine and sit beside the demo files — nothing is replaced.
          </p>
        </div>
        <button type="button" className="primary" onClick={onAddPdf} disabled={uploading}>
          {uploading ? <span className="spinner light" /> : <Icon name="plus" size={16} />}
          {uploading ? `Indexing ${percentLabel}` : 'Add PDF'}
        </button>
      </header>

      {uploading && upload && (
        <div className="uploadprogress" role="status" aria-live="polite">
          <div className="uploadprogresshead">
            <strong>{upload.name || 'PDF'}</strong>
            <span>
              {upload.cancelling ? 'stopping' : percent !== null ? `${percent}%` : 'starting'}
            </span>
          </div>
          <div
            className="progressbar"
            role="progressbar"
            aria-label="Indexing progress"
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={percent ?? undefined}
          >
            <span
              className={percent === null ? 'pending' : ''}
              style={{ width: percent === null ? '12%' : `${percent}%` }}
            />
          </div>
          <div className="uploadprogressfoot">
            <span>{uploadStage(upload)}</span>
            <button
              type="button"
              className="cancelupload"
              onClick={onCancelUpload}
              disabled={!upload.job || upload.cancelling}
            >
              {upload.cancelling ? 'Cancelling…' : 'Cancel'}
            </button>
          </div>
        </div>
      )}

      {error && (
        <div className="uploaderror">
          <strong>The PDF was not added.</strong>
          <span>{error}</span>
        </div>
      )}

      {notice && !error && !uploading && (
        <div className="uploadnotice" role="status">
          {notice}
        </div>
      )}

      <section className="docsection">
        <div className="docsectionhead">
          <h2>Your PDFs</h2>
          <span>{mine.length ? `${mine.length} added` : 'None yet'}</span>
        </div>

        {mine.length > 0 && (
          <div className="docrows">
            {mine.map((doc) => (
              <DocRow
                key={doc.id}
                doc={doc}
                onAsk={onAsk}
                onRemove={onRemove}
                removing={removing === doc.id}
              />
            ))}
          </div>
        )}

        <button
          type="button"
          className={`dropzone${mine.length ? ' small' : ''}`}
          onClick={onAddPdf}
          disabled={uploading}
        >
          {uploading ? <span className="spinner" /> : <Icon name="plus" size={18} />}
          <strong>{uploading ? `Indexing the PDF ${percentLabel}` : 'Add a PDF'}</strong>
          {!uploading && (
            <span>
              Chunked and embedded on this machine. The demo library keeps working and can still
              be asked on its own.
            </span>
          )}
        </button>
      </section>

      <section className="docsection">
        <div className="docsectionhead">
          <h2>Demo library</h2>
          <span>{demo.length} PDFs · bundled with the app · always available</span>
        </div>
        <div className="docrows">
          {demo.map((doc) => (
            <DocRow key={doc.id} doc={doc} onAsk={onAsk} />
          ))}
          {demo.length === 0 && (
            <p className="docnone">
              The bundled index is missing. Build it with <code>python -m src.corpus --build</code>.
            </p>
          )}
        </div>
      </section>
    </div>
  )
}

function DocRow({ doc, onAsk, onRemove, removing }) {
  return (
    <div className="docrow">
      <span className="docrowicon">
        <Icon name="documents" size={17} />
      </span>
      <span className="docrowtext">
        <strong>{doc.id}</strong>
        <span>
          {doc.pages.toLocaleString()} {doc.pages === 1 ? 'page' : 'pages'} ·{' '}
          {doc.demo ? 'demo' : 'added by you'}
        </span>
      </span>
      <button type="button" className="askdoc" onClick={() => onAsk(doc.id)}>
        Ask
        <Icon name="arrow" size={13} />
      </button>
      {onRemove && (
        <button
          type="button"
          className="removedoc"
          onClick={() => onRemove(doc.id)}
          disabled={removing}
          title={`Remove ${doc.id} from the index`}
          aria-label={`Remove ${doc.id}`}
        >
          {removing ? <span className="spinner" /> : <Icon name="close" size={14} />}
        </button>
      )}
    </div>
  )
}
