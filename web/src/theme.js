// Two themes: black (the default, set in styles.css) and white (themes.css), which is
// made for projectors and slides. The T key and the sidebar chip switch between them.
export const THEMES = ['black', 'white']

const KEY = 'pixelopdf.theme'

export function loadTheme() {
  try {
    const saved = localStorage.getItem(KEY)
    return THEMES.includes(saved) ? saved : 'black'
  } catch {
    return 'black'
  }
}

export function applyTheme(name, save = false) {
  const root = document.documentElement
  if (name === 'black') root.removeAttribute('data-theme')
  else root.setAttribute('data-theme', name)

  if (save) {
    try {
      localStorage.setItem(KEY, name)
    } catch {
      // storage can be unavailable; the theme then lasts for this window only
    }
  }
}

export function nextTheme(name) {
  return THEMES[(THEMES.indexOf(name) + 1) % THEMES.length]
}
