// The pixeloPDF mark, drawn inline so it needs no image file: a near-black page on a lime
// tile, a lime pixel P on it, and a magnifier over the corner. Fixed neon colours, so it looks
// the same on the black and the white theme. Same 16 x 16 grid as assets/pixelopdf-icon.svg,
// the small-size version of the .exe icon.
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
      <rect width="16" height="16" rx="3.5" fill="#bef264" />
      <path d="M2 1h9v1h-9zM2 2h9v1h-9zM2 3h2v1h-2zM9 3h2v1h-2zM2 4h2v1h-2zM6 4h2v1h-2zM9 4h5v1h-5zM2 5h2v1h-2zM9 5h5v1h-5zM2 6h2v1h-2zM6 6h8v1h-8zM2 7h2v1h-2zM6 7h2v1h-2zM9 7h5v1h-5zM2 8h2v1h-2zM11 8h3v1h-3zM2 9h4v1h-4zM7 9h3v1h-3zM11 9h3v1h-3zM2 10h3v1h-3zM7 10h3v1h-3zM12 10h2v1h-2zM2 11h4v1h-4zM7 11h3v1h-3zM11 11h3v1h-3zM2 12h4v1h-4zM13 12h1v1h-1zM2 13h6v1h-6zM9 13h3v1h-3zM2 14h11v1h-11z" fill="#0e0f13" />
      <path d="M4 3h5v1h-5zM4 4h2v1h-2zM8 4h1v1h-1zM4 5h5v1h-5zM4 6h2v1h-2zM4 7h2v1h-2zM8 7h1v1h-1zM4 8h7v1h-7zM6 9h1v1h-1zM10 9h1v1h-1zM5 10h2v1h-2zM10 10h2v1h-2zM6 11h1v1h-1zM10 11h1v1h-1zM6 12h7v1h-7zM8 13h1v1h-1zM12 13h2v1h-2zM13 14h1v1h-1z" fill="#bef264" />
      <path d="M11 2h1v1h-1zM11 3h2v1h-2z" fill="#718f3c" />
    </svg>
  )
}
