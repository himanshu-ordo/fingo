import { useId, type ComponentProps, type ReactNode } from 'react'
import { buttonClass, type Tone } from './button-class'

export function Button({
  tone,
  className = '',
  ...props
}: ComponentProps<'button'> & { tone?: Tone }) {
  return <button type="button" {...props} className={`${buttonClass(tone)} ${className}`} />
}

const FIELD =
  'w-full rounded-lg border border-line bg-white px-4 py-3 text-base text-ink aria-invalid:border-coral-deep'

interface FieldProps {
  label: string
  hint?: string
  errors?: string[]
}

export function Field({
  label,
  hint,
  errors,
  ...props
}: FieldProps & Omit<ComponentProps<'input'>, 'id'>) {
  const id = useId()
  return (
    <div>
      <label htmlFor={id} className="mb-1.5 block text-sm font-medium">
        {label}
      </label>
      <input
        {...props}
        id={id}
        aria-invalid={Boolean(errors?.length)}
        aria-describedby={`${id}-note`}
        className={FIELD}
      />
      <FieldNote id={`${id}-note`} hint={hint} errors={errors} />
    </div>
  )
}

export function FieldNote({ id, hint, errors }: { id: string } & Omit<FieldProps, 'label'>) {
  return (
    <div id={id} className="text-sm">
      {errors?.length ? (
        errors.map((error) => (
          <p key={error} className="mt-1.5 text-coral-deep">
            {error}
          </p>
        ))
      ) : hint ? (
        <p className="mt-1.5 text-ink-soft">{hint}</p>
      ) : null}
    </div>
  )
}

/** A problem that is not about one field. */
export function Problem({ children }: { children: ReactNode }) {
  return (
    <p role="alert" className="rounded-lg bg-[#fbe3de] px-4 py-3 text-sm text-[#842c1d]">
      {children}
    </p>
  )
}
