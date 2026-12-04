import { useSyncExternalStore } from 'react'

// Appearance: follow the system by default; the header switch can pin light or dark (kept in localStorage).
export type ThemeChoice = 'system' | 'light' | 'dark'
const KEY = 'trip-planner-theme'
const EVENT = 'themechange'

function systemDark(): boolean {
  return typeof matchMedia !== 'function' || matchMedia('(prefers-color-scheme: dark)').matches
}

export function getChoice(): ThemeChoice {
  try {
    const v = localStorage.getItem(KEY)
    return v === 'light' || v === 'dark' ? v : 'system'
  } catch {
    return 'system'
  }
}

export function resolve(choice: ThemeChoice): 'light' | 'dark' {
  return choice === 'system' ? (systemDark() ? 'dark' : 'light') : choice
}

/** Put the resolved theme on <html data-theme>, which the CSS tokens key off. */
export function applyTheme(choice: ThemeChoice = getChoice()): void {
  const theme = resolve(choice)
  document.documentElement.dataset.theme = theme
  document.querySelector('meta[name="theme-color"]')?.setAttribute('content', theme === 'dark' ? '#1c1c1e' : '#f5f6fa')
  window.dispatchEvent(new Event(EVENT))
}

export function setChoice(choice: ThemeChoice): void {
  try {
    if (choice === 'system') localStorage.removeItem(KEY)
    else localStorage.setItem(KEY, choice)
  } catch {
    // storage blocked: still switch for this page load
  }
  applyTheme(choice)
}

/** Call once at startup: apply now, and follow the system while the choice is "system". */
export function initTheme(): void {
  applyTheme()
  if (typeof matchMedia === 'function')
    matchMedia('(prefers-color-scheme: dark)').addEventListener('change', () => getChoice() === 'system' && applyTheme())
}

function subscribe(cb: () => void) {
  window.addEventListener(EVENT, cb)
  return () => window.removeEventListener(EVENT, cb)
}

export function useTheme(): { choice: ThemeChoice; theme: 'light' | 'dark' } {
  const choice = useSyncExternalStore(subscribe, getChoice)
  const theme = useSyncExternalStore(subscribe, () => (document.documentElement.dataset.theme as 'light' | 'dark') ?? resolve(choice))
  return { choice, theme }
}
