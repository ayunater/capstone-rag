import { useEffect, useState } from 'react'
import { fetchSettings, openLogs, saveSettings, testModels } from '../api'
import { Icon } from './Icons'

// Only these keys can be changed from the window. The embedding model is fixed
// once vectors exist; changing it means re-embedding the corpus from the CLI.
const EDITABLE = ['answer_model', 'top_k', 'hybrid', 'base_url', 'request_timeout']

function pick(values) {
  return Object.fromEntries(EDITABLE.map((key) => [key, values[key]]))
}

export default function Settings() {
  const [data, setData] = useState(null)
  const [form, setForm] = useState(null)
  const [saving, setSaving] = useState(false)
  const [testing, setTesting] = useState(false)
  const [test, setTest] = useState(null)
  const [note, setNote] = useState('')
  const [error, setError] = useState('')

  useEffect(() => {
    let live = true
    fetchSettings()
      .then((payload) => {
        if (!live) return
        setData(payload)
        setForm(pick(payload.values))
      })
      .catch((failure) => {
        if (live) setError(String(failure.message || failure))
      })
    return () => {
      live = false
    }
  }, [])

  if (error && !data) {
    return (
      <div className="docspage">
        <header className="docshead">
          <div>
            <h1>Settings</h1>
          </div>
        </header>
        <div className="uploaderror">
          <strong>The settings could not be read.</strong>
          <span>{error}</span>
        </div>
      </div>
    )
  }

  if (!data || !form) {
    return (
      <div className="docspage">
        <header className="docshead">
          <div>
            <h1>Settings</h1>
          </div>
        </header>
        <p className="muted">Reading the saved settings…</p>
      </div>
    )
  }

  const changed = Object.fromEntries(
    EDITABLE.filter((key) => form[key] !== data.values[key]).map((key) => [key, form[key]]),
  )
  const dirty = Object.keys(changed).length > 0

  const update = (key, value) => setForm((current) => ({ ...current, [key]: value }))

  const save = async (event) => {
    event.preventDefault()
    if (!dirty || saving) return
    setSaving(true)
    setError('')
    setNote('')
    try {
      const next = await saveSettings(changed)
      setData(next)
      setForm(pick(next.values))
      setNote('Saved. Changes apply to the next question; no restart is needed.')
    } catch (failure) {
      setError(String(failure.message || failure))
    } finally {
      setSaving(false)
    }
  }

  const runTest = async () => {
    if (testing) return
    setTesting(true)
    setError('')
    setNote('')
    try {
      setTest(await testModels())
    } catch (failure) {
      setError(String(failure.message || failure))
    } finally {
      setTesting(false)
    }
  }

  const showLogs = async () => {
    setError('')
    try {
      const payload = await openLogs()
      setNote(`Log folder: ${payload.path}`)
    } catch (failure) {
      setError(String(failure.message || failure))
    }
  }

  return (
    <div className="docspage settingspage">
      <header className="docshead">
        <div>
          <h1>Settings</h1>
          <p>
            The answer model, retrieval depth and Ollama address. Everything runs on this machine;
            nothing is sent to a cloud API. Saved values live in settings.json and are read again
            for every question.
          </p>
        </div>
        <button
          type="button"
          className="primary"
          onClick={runTest}
          disabled={testing}
          title="Ask Ollama which models are installed"
        >
          {testing ? <span className="spinner light" /> : <Icon name="settings" size={16} />}
          {testing ? 'Testing…' : 'Test Ollama'}
        </button>
      </header>

      {error && (
        <div className="uploaderror">
          <strong>That change did not stick.</strong>
          <span>{error}</span>
        </div>
      )}

      {note && <p className="settingsnote">{note}</p>}

      {test && (
        <div className={`testbox${test.ok ? ' ok' : ' bad'}`}>
          <strong>{test.message}</strong>
          {test.base_url && (
            <span>
              {test.base_url} · installed: {test.models.length ? test.models.join(', ') : 'none'}
            </span>
          )}
          {test.missing.length > 0 && (
            <>
              <span>Run these in a terminal, then press Test again:</span>
              <pre>
                {test.pulls.map((command) => (
                  <code key={command}>{command}</code>
                ))}
              </pre>
            </>
          )}
        </div>
      )}

      <form className="settingsform" onSubmit={save}>
        <section className="docsection">
          <div className="docsectionhead">
            <h2>Answer model</h2>
            <span>used for the reply only</span>
          </div>
          <label className="field">
            <span>Model name</span>
            <input
              type="text"
              value={form.answer_model}
              onChange={(event) => update('answer_model', event.target.value)}
              spellCheck={false}
            />
            <small>The installed default is qwen3.5:4b. A different tag must be pulled first.</small>
          </label>
        </section>

        <section className="docsection">
          <div className="docsectionhead">
            <h2>Retrieval</h2>
            <span>applies to the next question</span>
          </div>
          <div className="fieldrow">
            <label className="field">
              <span>Pages per question</span>
              <input
                type="number"
                min="1"
                max="10"
                value={form.top_k}
                onChange={(event) => update('top_k', Number(event.target.value))}
              />
              <small>Default 5, the value used in the Phase 1 scores.</small>
            </label>
            <label className="field">
              <span>Request timeout (seconds)</span>
              <input
                type="number"
                min="5"
                max="600"
                value={form.request_timeout}
                onChange={(event) => update('request_timeout', Number(event.target.value))}
              />
              <small>A cold 4B model can take a while for its first token.</small>
            </label>
          </div>
          <label className="toggle">
            <input
              type="checkbox"
              checked={form.hybrid}
              onChange={(event) => update('hybrid', event.target.checked)}
            />
            <span>
              <strong>Hybrid ranking</strong>
              <small>Cosine plus BM25, with the repeated-term gate (docs/hybrid-ranking.md).</small>
            </span>
          </label>
        </section>

        <section className="docsection">
          <div className="docsectionhead">
            <h2>Ollama</h2>
            <span>the local server both models use</span>
          </div>
          <label className="field">
            <span>Base URL</span>
            <input
              type="url"
              value={form.base_url}
              onChange={(event) => update('base_url', event.target.value)}
              spellCheck={false}
            />
            <small>Default http://127.0.0.1:11434. Changing this does not copy any model.</small>
          </label>
          <label className="field">
            <span>Embedding model (read-only)</span>
            <input type="text" value={data.values.embed_model} readOnly />
            <small>
              Fixed once vectors exist. To change it, rebuild with{' '}
              <code>python -m src.embed --build --force</code>.
            </small>
          </label>
        </section>

        <div className="settingsactions">
          <button type="submit" className="primary" disabled={!dirty || saving}>
            {saving ? <span className="spinner light" /> : null}
            {saving ? 'Saving…' : dirty ? 'Save changes' : 'Saved'}
          </button>
          <button type="button" className="askdoc" onClick={showLogs}>
            <Icon name="documents" size={14} />
            Open log folder
          </button>
        </div>
      </form>

      {data.overridden.length > 0 && (
        <p className="settingshint">
          Environment variables currently override: <code>{data.overridden.join(', ')}</code>. A
          saved value will not take effect for those keys until the variable is removed.
        </p>
      )}

      <footer className="settingsfoot">
        <span>
          settings <code>{data.settings_file}</code>
        </span>
        <span>
          log <code>{data.log_file}</code>
        </span>
      </footer>
    </div>
  )
}
