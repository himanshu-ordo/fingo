import { useLayoutEffect, useRef, useState, type KeyboardEvent } from 'react'
import './prompt-bar.css'

interface PromptBarProps {
  id: string
  value: string
  onChange: (value: string) => void
  placeholder: string
  /** What the round button does, for people who cannot see its arrow. */
  action: string
  busy: boolean
  /** It can be typed in, but not sent yet. */
  blocked?: boolean
  invalid?: boolean
  maxLength?: number
}

/** One line that grows with its text. Sends the form it is in with Enter. What helps or went wrong
 *  belongs in an element with the ID `<id>-note`. */
export function PromptBar({
  id,
  value,
  onChange,
  placeholder,
  action,
  busy,
  blocked = false,
  invalid = false,
  maxLength = 4000,
}: PromptBarProps) {
  const bar = useRef<HTMLDivElement>(null)
  const cursor = useRef<HTMLSpanElement>(null)
  const [at, setAt] = useState(0)

  useLayoutEffect(() => {
    const move = () => {
      if (!bar.current || !cursor.current) return
      // Stays clear of the round corners.
      const x = Math.min(Math.max(cursor.current.offsetLeft, 32), bar.current.clientWidth - 32)
      bar.current.style.setProperty('--x', `${x}px`)
    }
    move()
    addEventListener('resize', move)
    return () => removeEventListener('resize', move)
  }, [value, at])

  const onKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    // Enter also confirms a word in Japanese and other input methods. On a phone it is the only
    // way to a new line.
    if (event.key !== 'Enter' || event.shiftKey || event.nativeEvent.isComposing) return
    if (matchMedia('(pointer: coarse)').matches) return
    event.preventDefault()
    if (!busy && !blocked) event.currentTarget.form?.requestSubmit()
  }

  return (
    <div ref={bar} className="prompt-bar flex items-end">
      <div aria-hidden className="absolute inset-0 overflow-hidden rounded-[inherit]">
        <div className="prompt-light" />
      </div>
      <div className="prompt-text relative min-w-0 flex-1">
        <div aria-hidden>
          {value.slice(0, at)}
          <span ref={cursor}>{'\u200b'}</span>
          {value.slice(at)}
        </div>
        <textarea
          id={id}
          rows={1}
          maxLength={maxLength}
          value={value}
          onChange={(event) => {
            onChange(event.target.value)
            setAt(event.target.selectionEnd)
          }}
          onSelect={(event) => setAt(event.currentTarget.selectionEnd)}
          onKeyDown={onKeyDown}
          placeholder={placeholder}
          enterKeyHint="enter"
          aria-invalid={invalid}
          aria-describedby={`${id}-note`}
          className="placeholder:text-white/75"
        />
      </div>
      <button
        type="submit"
        disabled={busy || blocked}
        aria-label={action}
        title={action}
        className={`relative m-2 grid size-11 shrink-0 place-items-center rounded-full transition-colors disabled:cursor-not-allowed ${
          (value.trim() && !blocked) || busy ? 'bg-white text-ink hover:bg-paper' : 'button-glass-quiet'
        }`}
      >
        <svg aria-hidden viewBox="0 0 24 24" className="size-5" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
          {busy ? (
            <path d="M12 4a8 8 0 1 1-8 8" className="origin-center motion-safe:animate-spin" />
          ) : (
            <path d="M12 19V5m-6 6 6-6 6 6" />
          )}
        </svg>
      </button>
      <div aria-hidden className="prompt-lamp" />
    </div>
  )
}
