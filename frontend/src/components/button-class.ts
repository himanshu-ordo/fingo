export type Tone = keyof typeof TONES

const TONES = {
  primary: 'button-glass',
  // Takes its colour from what is around it: white on water, dark in a dialog.
  quiet: 'button-glass-quiet',
  dark: 'button-glass-edge bg-teal/90 text-white hover:bg-teal',
  danger: 'button-glass-edge bg-coral-deep/90 text-white hover:bg-coral-deep',
}

export const buttonClass = (tone: Tone = 'primary') =>
  `inline-flex min-h-11 items-center justify-center rounded-full px-6 text-sm font-medium transition-colors disabled:opacity-60 ${TONES[tone]}`
