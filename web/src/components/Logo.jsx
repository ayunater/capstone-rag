// The pixeloPDF mark, drawn inline so it needs no image file: a lime rounded
// tile with one bold dark P. It is the same geometry as assets/pixelopdf-icon.svg
// and the app icon (.ico / favicon), deliberately basic so it still reads at
// 16 px in the window title bar and taskbar. Fixed colours, so it looks the
// same on the black and the white theme.
export default function Logo({ size = 32 }) {
  return (
    <svg
      className="logo"
      viewBox="0 0 512 512"
      width={size}
      height={size}
      aria-hidden="true"
    >
      <rect x="16" y="16" width="480" height="480" rx="112" fill="#bef264" />
      <path d="M148 106h72v300h-72z" fill="#12150a" />
      <path d="M148 106h120a96 96 0 0 1 0 192h-120z" fill="#12150a" />
      <path d="M220 178h48a24 24 0 0 1 0 48h-48z" fill="#bef264" />
    </svg>
  )
}
