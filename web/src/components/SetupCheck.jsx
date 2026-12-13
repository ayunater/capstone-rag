// First-run check: is Ollama answering, and are both models installed?
//
// The check is one GET /api/setup on load, the same probe the Settings Test
// button uses. When it fails the app still opens (the index and the PDFs are
// readable), but every question needs the embedding model and every answer
// needs the chat model, so the banner says exactly which piece is missing and
// the command that fixes it. A failed probe is shown, not hidden: a clean
// machine should not reach its first question only to get an error string.
import { Icon } from './Icons'

export default function SetupCheck({ setup, checking, onRecheck, onDismiss }) {
  if (!setup || setup.ok) return null

  const missing = setup.missing || []
  const pulls = setup.pulls || []
  // `ollama pull` only helps if the daemon answered; when it is down we know
  // nothing about installed models, so the banner asks for `ollama serve` alone.
  const reachable = setup.reachable !== false

  return (
    <section className="setupcheck" aria-live="polite">
      <div className="setuphead">
        <Icon name="alert" size={16} />
        <span>Ollama is not ready</span>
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

      {reachable && pulls.length > 0 && (
        <pre className="setuppulls">
          {pulls.map((line) => (
            <code key={line}>{line}</code>
          ))}
        </pre>
      )}

      <div className="setupactions">
        <button type="button" className="setupretry" onClick={onRecheck} disabled={checking}>
          {checking ? <span className="spinner" /> : <Icon name="arrow" size={13} />}
          {checking ? 'Checking' : 'Check again'}
        </button>
        <span className="setupbase">
          {setup.base_url ? `Ollama at ${setup.base_url}` : 'Start Ollama, then check again.'}
        </span>
      </div>
    </section>
  )
}
