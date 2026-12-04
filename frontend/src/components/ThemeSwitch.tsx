import { setChoice, useTheme, type ThemeChoice } from '../theme'

const OPTIONS: [ThemeChoice, string, string][] = [
  ['system', '◐', 'System'],
  ['light', '☀', 'Light'],
  ['dark', '☾', 'Dark'],
]

/** Appearance: follow the system, or pin light or dark. */
export function ThemeSwitch() {
  const { choice } = useTheme()
  return (
    <div role="radiogroup" aria-label="Appearance" className="flex rounded-lg border border-line p-0.5">
      {OPTIONS.map(([value, icon, label]) => (
        <button
          key={value}
          role="radio"
          aria-checked={choice === value}
          aria-label={label}
          title={label}
          onClick={() => setChoice(value)}
          className={`flex h-8 min-w-8 items-center justify-center rounded-md px-2 text-[14px] ${choice === value ? 'bg-raised text-ink' : 'text-ink-3 hover:text-ink'}`}
        >
          <span aria-hidden>{icon}</span>
        </button>
      ))}
    </div>
  )
}
