export default function EmptyState({ documents, suggestions, onSuggestion, error }) {
  const shown = documents.slice(0, 3)
  const rest = documents.length - shown.length

  return (
    <div className="empty">
      <h1>Ask your PDFs</h1>
      <p className="lede">What do you want to find?</p>

      {error && (
        <div className="booterror">
          <strong>The Python API is not answering.</strong>
          <span>{error}</span>
          <code>python -m src.server --no-static</code>
        </div>
      )}

      <div className="cards">
        <section className="doccard">
          <div className="dochead">
            <h2>Indexed documents</h2>
            <span className="count">{documents.length}</span>
          </div>

          {documents.length === 0 ? (
            <p className="docempty">Nothing indexed yet. Build the index before asking.</p>
          ) : (
            <>
              <ul className="doclist">
                {shown.map((doc) => (
                  <li key={doc.id}>
                    <span className="docname">{doc.id}</span>
                    <span className="pages">{doc.pages} pp</span>
                  </li>
                ))}
              </ul>
              {rest > 0 && <p className="more">+{rest} more in the index</p>}
            </>
          )}
        </section>

        {suggestions.map((item) => (
          <button
            key={item.tag}
            type="button"
            className="sugg"
            onClick={() => onSuggestion(item)}
            title={`Scope to ${item.doc_id} and fill the question`}
          >
            <span className="tag">{item.tag}</span>
            <span className="suggq">{item.question}</span>
            <span className="from">{item.doc_id}</span>
          </button>
        ))}

        {suggestions.length === 0 && (
          <div className="sugg suggempty">
            Sample questions come from <code>data/questions.jsonl</code>; they appear here once
            the sheet is present.
          </div>
        )}
      </div>
    </div>
  )
}
