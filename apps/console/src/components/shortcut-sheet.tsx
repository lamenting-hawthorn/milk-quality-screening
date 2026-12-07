import { Modal } from './modal'
import { Kbd, Mod } from './kit'

export const SHORTCUT_GROUPS: { title: string; rows: { keys: string[]; label: string }[] }[] = [
  {
    title: 'Everywhere',
    rows: [
      { keys: ['mod', 'K'], label: 'Open the command palette' },
      { keys: ['?'], label: 'Show this sheet' },
      { keys: ['g', 'o'], label: 'Go to Overview' },
      { keys: ['g', 'c'], label: 'Go to Cases' },
      { keys: ['g', 's'], label: 'Go to Societies and routes' },
      { keys: ['g', 'l'], label: 'Go to Lab' },
      { keys: ['g', 'r'], label: 'Go to Reports' },
      { keys: ['g', 'd'], label: 'Go to Devices and integrity' },
      { keys: ['g', ','], label: 'Go to Settings' },
    ],
  },
  {
    title: 'Case list',
    rows: [
      { keys: ['j'], label: 'Next case (or ↓)' },
      { keys: ['k'], label: 'Previous case (or ↑)' },
      { keys: ['Enter'], label: 'Open the peek panel' },
      { keys: ['o'], label: 'Open the full case' },
      { keys: ['Esc'], label: 'Close the peek panel or clear the selection' },
      { keys: ['x'], label: 'Select or clear the current case' },
      { keys: ['shift', 'A'], label: 'Select all cases in view' },
      { keys: ['s'], label: 'Change status' },
      { keys: ['p'], label: 'Show priority details' },
      { keys: ['a'], label: 'Acknowledge' },
      { keys: ['/'], label: 'Search the list' },
    ],
  },
  {
    title: 'Case page',
    rows: [
      { keys: ['s'], label: 'Change status' },
      { keys: ['a'], label: 'Acknowledge' },
      { keys: ['Esc'], label: 'Back to the list' },
    ],
  },
]

export function ShortcutSheet({ open, onOpenChange, groups }: { open: boolean; onOpenChange: (o: boolean) => void; groups: typeof SHORTCUT_GROUPS }) {
  return (
    <Modal open={open} onOpenChange={onOpenChange} title="Keyboard shortcuts" description="Shortcuts do not fire while you type in a field." size="lg">
      <div className="grid gap-5 sm:grid-cols-2">
        {groups.map((g) => (
          <section key={g.title}>
            <h3 className="mb-1.5 text-caption-1-medium text-text-secondary">{g.title}</h3>
            <ul className="flex flex-col">
              {g.rows.map((r) => (
                <li key={r.label} className="flex h-7 items-center justify-between gap-3 text-caption-1-regular">
                  <span>{r.label}</span>
                  <span className="flex shrink-0 gap-1">
                    {r.keys.map((k) => (
                      <Kbd key={k}>{k === 'mod' ? <Mod /> : k}</Kbd>
                    ))}
                  </span>
                </li>
              ))}
            </ul>
          </section>
        ))}
      </div>
    </Modal>
  )
}
