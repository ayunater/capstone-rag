export default function Placeholder({ title, week, children }) {
  return (
    <div className="placeholder">
      <div className="placeholderhead">
        <h1>{title}</h1>
        <span className="weekchip">{week}</span>
      </div>
      <div className="placeholderbody">{children}</div>
    </div>
  )
}
