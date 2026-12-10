// One streaming request. The server writes newline-delimited JSON and closes;
// `fetch` hands us the body as a byte stream, so we decode, split on newlines
// and hand each event to the caller as soon as it lands.
export async function streamAsk({ question, doc, session }, onEvent) {
  const response = await fetch('/api/ask', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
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
