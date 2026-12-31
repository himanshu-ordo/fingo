export type Tone = keyof typeof TONES

const TONES = {
  primary: 'bg-white text-ink hover:bg-paper',
  // Takes its colour from what is around it: white on water, dark in a dialog.
  quiet: 'hover:bg-current/10',
  dark: 'bg-teal text-white hover:bg-deep',
  danger: 'bg-coral-deep text-white hover:bg-[#842c1d]',
}

export const buttonClass = (tone: Tone = 'primary') =>
  `inline-flex min-h-11 items-center justify-center rounded-full px-6 text-sm font-medium transition-colors disabled:opacity-60 ${TONES[tone]}`
