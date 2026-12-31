export type Tone = keyof typeof TONES

const TONES = {
  primary: 'bg-teal text-white hover:bg-ink',
  quiet: 'text-ink hover:bg-ink/8',
  light: 'bg-white text-ink hover:bg-paper',
  danger: 'bg-coral-deep text-white hover:bg-[#842c1d]',
}

export const buttonClass = (tone: Tone = 'primary') =>
  `inline-flex min-h-11 items-center justify-center rounded-full px-6 text-sm font-medium transition-colors disabled:opacity-60 ${TONES[tone]}`
