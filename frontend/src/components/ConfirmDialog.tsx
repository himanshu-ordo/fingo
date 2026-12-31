import { useRef, useState, type ReactNode } from 'react'
import { toFormErrors } from '../lib/api'
import { Button, Problem } from './ui'

interface Props {
  /** The button that opens the dialog, and the one that confirms. */
  action: string
  busy: string
  keep: string
  title: string
  children: ReactNode
  onConfirm: () => Promise<void>
  onOpen?: () => void
  disabled?: boolean
  /** What it does cannot be undone. */
  dangerous?: boolean
}

/** Asks before something important happens. */
export function ConfirmDialog({
  action,
  busy,
  keep,
  title,
  children,
  onConfirm,
  onOpen,
  disabled,
  dangerous = true,
}: Props) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [working, setWorking] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const confirm = async () => {
    setWorking(true)
    try {
      await onConfirm()
      dialog.current?.close()
    } catch (cause) {
      setError(toFormErrors(cause).form)
    }
    setWorking(false)
  }

  return (
    <>
      <Button
        tone="quiet"
        disabled={disabled}
        onClick={() => {
          onOpen?.()
          dialog.current?.showModal()
        }}
      >
        {action}
      </Button>
      <dialog
        ref={dialog}
        aria-label={title}
        onClose={() => setError(null)}
        className="m-auto w-[min(26rem,calc(100vw-3rem))] rounded-2xl bg-paper p-7 text-ink backdrop:bg-deep/60"
      >
        <h2 className="font-display text-3xl font-medium wrap-anywhere">{title}</h2>
        <p className="mt-3 text-ink-soft">{children}</p>
        {error && (
          <div className="mt-4">
            <Problem>{error}</Problem>
          </div>
        )}
        <div className="mt-6 flex flex-wrap justify-end gap-2">
          <Button tone="quiet" onClick={() => dialog.current?.close()}>
            {keep}
          </Button>
          <Button tone={dangerous ? 'danger' : 'dark'} disabled={working} onClick={() => void confirm()}>
            {working ? busy : action}
          </Button>
        </div>
      </dialog>
    </>
  )
}
