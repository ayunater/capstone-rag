// Hand-drawn 20px stroke icons, one per nav item plus two for empty states.
// Inline SVG keeps the build free of an icon package and keeps the app offline.
export function Icon({ name, size = 18 }) {
  const common = {
    width: size,
    height: size,
    viewBox: '0 0 24 24',
    fill: 'none',
    stroke: 'currentColor',
    strokeWidth: 1.7,
    strokeLinecap: 'round',
    strokeLinejoin: 'round',
    'aria-hidden': true,
  }

  switch (name) {
    case 'ask':
      return (
        <svg {...common}>
          <path d="M21 11.5a8.4 8.4 0 0 1-9 8.4 9.9 9.9 0 0 1-2.8-.4L4 21l1.5-4.2A8.1 8.1 0 0 1 3 11.5 8.4 8.4 0 0 1 12 3a8.4 8.4 0 0 1 9 8.5Z" />
        </svg>
      )
    case 'documents':
      return (
        <svg {...common}>
          <path d="M8 3h8.5L20 6.5V18a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2Z" />
          <path d="M16 3v4h4" />
          <path d="M4 7v11a3 3 0 0 0 3 3h9" />
        </svg>
      )
    case 'history':
      return (
        <svg {...common}>
          <circle cx="12" cy="12" r="8.5" />
          <path d="M12 7.5V12l3 2" />
        </svg>
      )
    case 'alert':
      return (
        <svg {...common}>
          <path d="M12 4 21 20H3L12 4Z" />
          <path d="M12 10v4M12 17v.4" />
        </svg>
      )
    case 'settings':
      return (
        <svg {...common}>
          <path d="M4 7h9M17 7h3M4 17h3M11 17h9" />
          <circle cx="15" cy="7" r="2" />
          <circle cx="9" cy="17" r="2" />
        </svg>
      )
    case 'page':
      return (
        <svg {...common}>
          <rect x="4" y="3" width="16" height="18" rx="2" />
          <path d="M8 8h8M8 12h8M8 16h5" />
        </svg>
      )
    case 'send':
      return (
        <svg {...common} strokeWidth={1.9}>
          <path d="M12 19V5M6 11l6-6 6 6" />
        </svg>
      )
    case 'text':
      return (
        <svg {...common}>
          <path d="M5 6h14M5 10h14M5 14h9M5 18h6" />
        </svg>
      )
    case 'image':
      return (
        <svg {...common}>
          <rect x="3.5" y="4.5" width="17" height="15" rx="2.5" />
          <circle cx="9" cy="10" r="1.6" />
          <path d="m4.5 17 4.7-4.6 3.3 3.2 2.6-2.5 4.4 4.4" />
        </svg>
      )
    case 'table':
      return (
        <svg {...common}>
          <rect x="3.5" y="4.5" width="17" height="15" rx="2.5" />
          <path d="M3.5 9.5h17M9.5 9.5v10M15 9.5v10" />
        </svg>
      )
    case 'plus':
      return (
        <svg {...common}>
          <path d="M12 5v14M5 12h14" />
        </svg>
      )
    case 'arrow':
      return (
        <svg {...common}>
          <path d="M6 18 18 6M9 6h9v9" />
        </svg>
      )
    case 'close':
      return (
        <svg {...common}>
          <path d="m6 6 12 12M18 6 6 18" />
        </svg>
      )
    case 'stop':
      return (
        <svg {...common} fill="currentColor" stroke="none">
          <rect x="6.5" y="6.5" width="11" height="11" rx="2.5" />
        </svg>
      )
    case 'sparkle':
      return (
        <svg {...common} strokeWidth={1.5}>
          <path d="M12 3.5c.6 4.6 1.9 6 6.5 6.5-4.6.6-5.9 1.9-6.5 6.5-.6-4.6-1.9-5.9-6.5-6.5 4.6-.5 5.9-1.9 6.5-6.5Z" />
          <path d="M18.5 15.5c.3 2 .9 2.6 2.9 2.9-2 .3-2.6.9-2.9 2.9-.3-2-.9-2.6-2.9-2.9 2-.3 2.6-.9 2.9-2.9Z" />
        </svg>
      )
    default:
      return null
  }
}
