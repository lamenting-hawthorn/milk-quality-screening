// Form controls for the console. They build on BoardUI and React Aria: the label, hint and error text are wired by
// React Aria, so a screen reader reads each field with its label. Screens use these and never a raw <input> or <select>.
import { RiCheckLine, RiUploadLine } from '@remixicon/react'
import type { ReactNode } from 'react'
import { Button as AriaButton, Checkbox as AriaCheckbox, FileTrigger, FieldError, Text, TextArea as AriaTextArea, TextField as AriaTextField } from 'react-aria-components'
import { hintTextClassName } from '@/components/base/input/hint-text'
import { Input, inputElementClassName } from '@/components/base/input/input'
import { Label } from '@/components/base/input/label'
import { Select as BoardSelect, SelectItem } from '@/components/base/select/select'
import { cx } from '@/utils/cx'

export { Input }

/** A labelled multi-line field. */
export function TextArea({ label, hint, value, onChange, maxLength, rows = 3, isRequired, isDisabled, errorMessage }: { label: string; hint?: ReactNode; value: string; onChange: (v: string) => void; maxLength?: number; rows?: number; isRequired?: boolean; isDisabled?: boolean; errorMessage?: string }) {
  return (
    <AriaTextField value={value} onChange={onChange} maxLength={maxLength} isRequired={isRequired} isDisabled={isDisabled} isInvalid={!!errorMessage} className="group flex w-full flex-col items-start gap-1">
      <Label isRequired={isRequired}>{label}</Label>
      <AriaTextArea
        rows={rows}
        className={cx(
          inputElementClassName,
          't-fast w-full resize-none rounded-xl border border-border-button-default bg-background-primary-default px-3 py-2 text-body-regular text-text-primary outline-none',
          'placeholder:text-text-placeholder hover:border-border-button-hover focus-visible:ring-2 focus-visible:ring-border-focus-ring disabled:opacity-50',
        )}
      />
      {hint && <Text slot="description" className={hintTextClassName(false)}>{hint}</Text>}
      <FieldError className={hintTextClassName(true)}>{errorMessage}</FieldError>
    </AriaTextField>
  )
}

/** A labelled single-choice menu (React Aria Select, drawn by BoardUI). */
export function SelectField<T extends string>({ label, value, onChange, options, isRequired, isDisabled, placeholder, hint, className, testId }: { testId?: string; label: string; value: T | ''; onChange: (v: T) => void; options: readonly (readonly [T, string])[]; isRequired?: boolean; isDisabled?: boolean; placeholder?: string; hint?: ReactNode; className?: string }) {
  return (
    <div className={cx('flex w-full flex-col gap-1', className)}>
      <BoardSelect label={label} selectedKey={value === '' ? null : value} onSelectionChange={(key) => key != null && onChange(String(key) as T)} isRequired={isRequired} isDisabled={isDisabled} placeholder={placeholder ?? 'Choose'} className="w-full" triggerClassName="w-full" triggerTestId={testId}>
        {options.map(([v, text]) => (
          <SelectItem key={v} id={v} textValue={text} data-testid={testId ? `${testId}-option-${v}` : undefined}>
            {text}
          </SelectItem>
        ))}
      </BoardSelect>
      {hint && <p className={hintTextClassName(false)}>{hint}</p>}
    </div>
  )
}

/** A checkbox with a visible label. The box has a 24 px hit area through its label. */
export function Checkbox({ isSelected, onChange, children, isDisabled, 'aria-label': ariaLabel, className }: { isSelected: boolean; onChange: (v: boolean) => void; children?: ReactNode; isDisabled?: boolean; 'aria-label'?: string; className?: string }) {
  return (
    <AriaCheckbox isSelected={isSelected} onChange={onChange} isDisabled={isDisabled} aria-label={ariaLabel} className={cx('group/checkbox flex min-h-6 cursor-default items-start gap-2 text-body-2-regular outline-none', className)}>
      {({ isSelected: on, isFocusVisible }) => (
        <>
          <span className={cx('t-fast mt-0.5 grid size-4 shrink-0 place-items-center rounded-sm border', on ? 'border-accent-600 bg-accent-600 text-text-white' : 'border-border-button-default bg-background-primary-default', isFocusVisible && 'ring-2 ring-border-focus-ring')}>
            {on && <RiCheckLine className="size-3" aria-hidden />}
          </span>
          {children && <span className="min-w-0">{children}</span>}
        </>
      )}
    </AriaCheckbox>
  )
}

/** A button that opens the file picker. The file never leaves the browser until a person starts the upload. */
export function FilePickButton({ label, accept, onFile, isDisabled, testId, inputTestId, allowsMultiple }: { inputTestId?: string; label: string; accept: string[]; onFile: (file: File) => void; isDisabled?: boolean; testId?: string; allowsMultiple?: boolean }) {
  return (
    <FileTrigger data-testid={inputTestId} acceptedFileTypes={accept} allowsMultiple={allowsMultiple} onSelect={(files) => { for (const f of Array.from(files ?? [])) onFile(f) }}>
      <AriaButton
        isDisabled={isDisabled}
        data-testid={testId}
        className="t-fast inline-flex h-8 min-w-6 cursor-default items-center gap-1.5 rounded-lg border border-border-button-default bg-background-primary-default px-3 text-body-2-medium text-text-primary outline-none hover:bg-background-secondary-hover focus-visible:ring-2 focus-visible:ring-border-focus-ring disabled:opacity-50"
      >
        <RiUploadLine className="size-4" aria-hidden /> {label}
      </AriaButton>
    </FileTrigger>
  )
}
