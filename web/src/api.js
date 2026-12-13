// The packaged server injects a random token into index.html and requires it
// on POST/DELETE. A dev build served by Vite has no meta tag, so the header is
// simply omitted there (the API runs API-only, same as before).
function apiHeaders(extra = {}) {
  const token = document.querySelector('meta[name="api-token"]')?.content
  return token ? { ...extra, 'X-API-Token': token } : extra
}

// Upload a PDF as raw bytes. The name travels in the query string, so the
// server needs no multipart parser (Python 3.14 no longer ships `cgi`).
export async function uploadPdf(file) {
  const response = await fetch(`/api/upload?name=${encodeURIComponent(file.name)}`, {
    method: 'POST',
    headers: apiHeaders({ 'Content-Type': 'application/pdf' }),
    body: file,
  })
  const payload = await response.json().catch(() => ({}))
  if (!response.ok) {
    throw new Error(payload.error || `the upload returned ${response.status}`)
  }
  return payload
}

export async function removePdf(docId) {
  const response = await fetch(`/api/documents?doc=${encodeURIComponent(docId)}`, {
    method: 'DELETE',
    headers: apiHeaders(),
  })
  const payload = await response.json().catch(() => ({}))
  if (!response.ok) {
    throw new Error(payload.error || `the removal returned ${response.status}`)
  }
  return payload
}

async function postJson(path, body = {}) {
  const response = await fetch(path, {
    method: 'POST',
    headers: apiHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify(body),
  })
  const payload = await response.json().catch(() => ({}))
  if (!response.ok) {
    throw new Error(payload.error || `the request returned ${response.status}`)
  }
  return payload
}

export async function fetchSettings() {
  const response = await fetch('/api/settings')
  const payload = await response.json().catch(() => ({}))
  if (!response.ok) {
    throw new Error(payload.error || `the settings returned ${response.status}`)
  }
  return payload
}

// The first-run probe. Same fields as POST /api/test, but a plain GET so the
// window can ask before the user changes anything.
export async function fetchSetup() {
  const response = await fetch('/api/setup')
  const payload = await response.json().catch(() => ({}))
  if (!response.ok) {
    throw new Error(payload.error || `the setup check returned ${response.status}`)
  }
  return payload
}

export function saveSettings(changes) {
  return postJson('/api/settings', { changes })
}

export function testModels() {
  return postJson('/api/test')
}

export function openLogs() {
  return postJson('/api/logs/open')
}

// One streaming request. The server writes newline-delimited JSON and closes;
// `fetch` hands us the body as a byte stream, so we decode, split on newlines
// and hand each event to the caller as soon as it lands.
export async function streamAsk({ question, doc, session }, onEvent) {
  const response = await fetch('/api/ask', {
    method: 'POST',
    headers: apiHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify({ question, doc: doc || null, session }),
  })

  if (!response.ok) {
    const detail = await response.text()
    throw new Error(`the API returned ${response.status}${detail ? `: ${detail}` : ''}`)
  }
  if (!response.body) throw new Error('this browser cannot read a streaming response')

  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''

  for (;;) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })

    let newline
    while ((newline = buffer.indexOf('\n')) >= 0) {
      const line = buffer.slice(0, newline).trim()
      buffer = buffer.slice(newline + 1)
      if (line) onEvent(JSON.parse(line))
    }
  }

  const tail = buffer.trim()
  if (tail) onEvent(JSON.parse(tail))
}
