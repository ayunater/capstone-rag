// The pixeloPDF mark, drawn inline so it needs no image file: a glowing lime
// tile with code brackets and a pixel P under a magnifier. It is the same
// artwork as assets/pixelopdf-icon.svg and the app icon (.ico / favicon).
// Filter ids are unique per instance so multiple logos cannot collide.
import { useId } from 'react'

export default function Logo({ size = 32 }) {
  const uid = useId().replace(/:/g, '')
  const neon = `${uid}-neon`
  const glassGlow = `${uid}-glass-glow`
  return (
    <svg
      className="logo"
      viewBox="0 0 32 32"
      width={size}
      height={size}
      aria-hidden="true"
    >
      <defs>
        <filter id={neon} x="-50%" y="-50%" width="200%" height="200%">
          <feGaussianBlur stdDeviation="1.1" result="blur" />
          <feFlood floodColor="#c4fa68" floodOpacity=".85" />
          <feComposite in2="blur" operator="in" />
          <feMerge>
            <feMergeNode />
            <feMergeNode in="SourceGraphic" />
          </feMerge>
        </filter>
        <filter id={glassGlow} x="-100%" y="-100%" width="300%" height="300%">
          <feGaussianBlur stdDeviation=".65" result="blur" />
          <feFlood floodColor="#e1ffa6" />
          <feComposite in2="blur" operator="in" />
          <feMerge>
            <feMergeNode />
            <feMergeNode in="SourceGraphic" />
          </feMerge>
        </filter>
      </defs>

      <path
        filter={`url(#${neon})`}
        fill="#c4fa68"
        d="M6 2h17l7 7v17a4 4 0 0 1-4 4H6a4 4 0 0 1-4-4V6a4 4 0 0 1 4-4Z"
      />

      <path fill="#94c54f" d="m23 2 7 7h-5a2 2 0 0 1-2-2Z" />

      <path
        fill="#1c1f27"
        d="M6 10h5v2H8v12h3v2H6Zm15 0h5v16h-5v-2h3V12h-3Zm-8 4 3-2h2v10h2v2h-8v-2h3v-6l-2 1Z"
      />

      <g filter={`url(#${glassGlow})`}>
        <path
          d="m24.2 19.2 2.8 2.8"
          fill="none"
          stroke="#1c1f27"
          strokeWidth="3.2"
          strokeLinecap="round"
        />
        <circle
          cx="22"
          cy="17"
          r="3.2"
          fill="#e1ffa6"
          fillOpacity=".22"
          stroke="#1c1f27"
          strokeWidth="2.8"
        />
        <path
          d="m24.2 19.2 2.8 2.8"
          fill="none"
          stroke="#94c54f"
          strokeWidth="1.5"
          strokeLinecap="round"
        />
        <circle
          cx="22"
          cy="17"
          r="3.2"
          fill="none"
          stroke="#c4fa68"
          strokeWidth="1.5"
        />
      </g>
    </svg>
  )
}
