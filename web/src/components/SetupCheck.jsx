// First-run check: is LM Studio answering, and are both models available?
//
// The check is one GET /api/setup on load, the same probe the Settings Test
// button uses. When it fails the app still opens (the index and the PDFs are
// readable), but every question needs the embedding model and every answer
// needs the chat model, so the banner says exactly which piece is missing and
// what to do next. A failed probe is shown, not hidden: a clean machine should
// not reach its first question only to get an error string.
import { Icon } from './Icons'

export default function SetupCheck({ setup, checking, onRecheck, onDismiss }) {
  if (!setup || setup.ok) return null

  const missing = setup.missing || []
  const reachable = setup.reachable !== false
  const label = setup.provider_label || 'The model server'

  return (
    <section className="setupcheck" aria-live="polite">
      <div className="setuphead">
        <Icon name="alert" size={16} />
        <span>{label} is not ready</span>
        <button
          type="button"
          className="setupclose"
          onClick={onDismiss}
          aria-label="Hide this check"
          title="Hide until the next launch"
        >
          <Icon name="close" size={13} />
        </button>
      </div>

      <p className="setupmsg">{setup.message || 'The model server did not answer.'}</p>

      {reachable && missing.length > 0 && (
        <p className="setupmissing">
          Missing:{' '}
          {missing.map((name, index) => (
            <span key={name}>
              {index > 0 && ', '}
              <strong>{name}</strong>
            </span>
          ))}
        </p>
      )}

      {setup.hint && <p className="setuphint">{setup.hint}</p>}

      <div className="setupactions">
        <button type="button" className="setupretry" onClick={onRecheck} disabled={checking}>
          {checking ? <span className="spinner" /> : <Icon name="arrow" size={13} />}
          {checking ? 'Checking' : 'Check again'}
        </button>
        <span className="setupbase">
          {setup.base_url
            ? `${label} at ${setup.base_url}`
            : 'Start the model server, then check again.'}
        </span>
      </div>
    </section>
  )
}
