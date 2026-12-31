import { useMedia } from '../../lib/media'
import { useOceanSettings } from './settings'

/** Not needed when the system already asks for less motion: nothing moves then. */
export function PauseMotion() {
  const { paused, set } = useOceanSettings()
  if (useMedia('(prefers-reduced-motion: reduce)')) return null
  return (
    <button
      type="button"
      onClick={() => set('paused', !paused)}
      className="min-h-11 rounded-full px-5 text-sm font-medium underline underline-offset-4"
    >
      {paused ? 'Resume motion' : 'Pause motion'}
    </button>
  )
}
