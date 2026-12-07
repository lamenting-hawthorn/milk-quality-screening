import { Popover } from '@base-ui/react/popover'
import { Command } from 'cmdk'
import { RiCheckLine } from '@remixicon/react'
import type { ReactNode } from 'react'
import { cx } from '@/utils/cx'

export interface PickerItem {
  value: string
  label: string
  icon?: ReactNode
  hint?: string
  /** If set, the item cannot be chosen. The text says why. */
  disabledReason?: string | null
  selected?: boolean
}

interface PickerProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  items: PickerItem[]
  onSelect: (value: string) => void
  placeholder?: string
  /** The element that the popup attaches to. */
  anchor?: Element | null
  /** If given, this node is the trigger and the popup opens beside it. */
  trigger?: ReactNode
  triggerClassName?: string
  triggerLabel?: string
  align?: 'start' | 'center' | 'end'
  footer?: ReactNode
  /** Keep the popup open after a choice. Use it for multi-select lists. */
  keepOpen?: boolean
}

/** A searchable list in a popup. Arrow keys move, Enter chooses, Escape closes. */
export function Picker({ open, onOpenChange, items, onSelect, placeholder = 'Search', anchor, trigger, triggerClassName, triggerLabel, align = 'start', footer, keepOpen }: PickerProps) {
  return (
    <Popover.Root open={open} onOpenChange={onOpenChange}>
      {trigger && (
        <Popover.Trigger className={triggerClassName} aria-label={triggerLabel} onClick={(e) => e.stopPropagation()}>
          {trigger}
        </Popover.Trigger>
      )}
      <Popover.Portal>
        <Popover.Positioner anchor={anchor ?? undefined} align={align} sideOffset={4} className="z-50">
          <Popover.Popup className="w-60 overflow-hidden rounded-xl border border-separator-border bg-background-primary-default text-text-primary shadow-xl outline-none transition-[opacity,transform] duration-150 data-[ending-style]:opacity-0 data-[starting-style]:scale-[0.98] data-[starting-style]:opacity-0">
            <Command loop label={placeholder}>
              <Command.Input autoFocus placeholder={placeholder} className="h-9 w-full border-b border-separator-border bg-transparent px-3 text-body-2-regular outline-none placeholder:text-text-secondary" />
              <Command.List className="max-h-64 overflow-auto p-1">
                <Command.Empty className="px-2 py-3 text-center text-caption-1-regular text-text-secondary">No match</Command.Empty>
                {items.map((it) => (
                  <Command.Item
                    key={it.value}
                    value={`${it.label} ${it.value}`}
                    disabled={!!it.disabledReason}
                    onSelect={() => {
                      onSelect(it.value)
                      if (!keepOpen) onOpenChange(false)
                    }}
                    className={cx(
                      'flex min-h-8 cursor-default items-center gap-2 rounded-md px-2 py-1 text-body-2-regular outline-none',
                      'data-[selected=true]:bg-background-secondary-hover data-[disabled=true]:opacity-45',
                    )}
                  >
                    {it.icon}
                    <span className="min-w-0 flex-1">
                      <span className="block truncate">{it.label}</span>
                      {(it.disabledReason || it.hint) && <span className="block truncate text-caption-2-regular text-text-secondary">{it.disabledReason ?? it.hint}</span>}
                    </span>
                    {it.selected && <RiCheckLine className="size-3.5 text-text-secondary" aria-label="Current" />}
                  </Command.Item>
                ))}
              </Command.List>
              {footer && <div className="border-t border-separator-border px-3 py-2 text-caption-2-regular text-text-secondary">{footer}</div>}
            </Command>
          </Popover.Popup>
        </Popover.Positioner>
      </Popover.Portal>
    </Popover.Root>
  )
}
