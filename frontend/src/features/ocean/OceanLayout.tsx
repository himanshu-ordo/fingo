import { Outlet } from 'react-router'
import { useMedia } from '../../lib/media'
import './ocean.css'
import { PauseMotion } from './PauseMotion'
import { useOceanSettings } from './settings'
import { useWaterScene } from './useWaterScene'

/** Every page except the landing page: content on top of a calm, slightly blurred sea.
    The sea stays mounted between pages, so it never restarts. */
export function OceanLayout() {
  const { night, paused } = useOceanSettings()
  const reducedMotion = useMedia('(prefers-reduced-motion: reduce)')
  const { canvas, ready } = useWaterScene({ night, moving: !reducedMotion && !paused })

  return (
    <div className="ocean" data-night={night} data-drawn={ready}>
      <div aria-hidden className="ocean-back">
        <canvas ref={canvas} />
      </div>
      <div className="relative flex min-h-svh flex-col">
        <div className="flex grow flex-col">
          <Outlet />
        </div>
        <footer className="flex justify-center pb-3">
          <PauseMotion />
        </footer>
      </div>
    </div>
  )
}
