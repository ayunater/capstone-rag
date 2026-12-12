// The pixeloPDF mark, drawn inline so it needs no image file: a bold pixel P on an orange
// tile. Fixed colours, so it looks the same on the black and the white theme. Same 16 x 16
// grid as assets/pixelopdf-icon.svg, which is the small-size version of the .exe icon.
export default function Logo({ size = 32 }) {
  return (
    <svg
      className="logo"
      viewBox="0 0 16 16"
      width={size}
      height={size}
      shapeRendering="crispEdges"
      aria-hidden="true"
    >
      <rect width="16" height="16" rx="3.5" fill="#ff5a14" />
      <path d="M4 2h8v1h-8zM4 3h8v1h-8zM4 4h2v1h-2zM10 4h2v1h-2zM4 5h2v1h-2zM10 5h2v1h-2zM4 6h2v1h-2zM10 6h2v1h-2zM4 7h8v1h-8zM4 8h8v1h-8zM4 9h2v1h-2zM4 10h2v1h-2zM4 11h2v1h-2zM4 12h2v1h-2zM4 13h2v1h-2z" fill="#fff8ec" />
    </svg>
  )
}
