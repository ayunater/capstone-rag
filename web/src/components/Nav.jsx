import { Icon } from './Icons'

const ITEMS = [
  { key: 'ask', label: 'Ask' },
  { key: 'documents', label: 'Documents' },
  { key: 'history', label: 'History' },
  { key: 'settings', label: 'Settings' },
]

export default function Nav({ route, onRoute }) {
  return (
    <nav className="nav" aria-label="Sections">
      <div className="brand">
        <strong>capstone</strong>
        <span>PDF assistant</span>
      </div>

      <div className="navlist">
        {ITEMS.map((item) => (
          <button
            key={item.key}
            type="button"
            className={`navitem${route === item.key ? ' active' : ''}`}
            aria-current={route === item.key ? 'page' : undefined}
            onClick={() => onRoute(item.key)}
          >
            <Icon name={item.key} />
            <span>{item.label}</span>
          </button>
        ))}
      </div>

      <div className="navfoot">
        <span className="dot" />
        <span>on-device · Ollama</span>
      </div>
    </nav>
  )
}
