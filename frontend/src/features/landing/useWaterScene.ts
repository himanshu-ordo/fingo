import { useEffect, useRef, useState } from 'react'
import { WaterScene } from './water-scene'

/** Runs the water scene, and reports whether it is drawing or the plain fallback should show. */
export function useWaterScene({ night, moving }: { night: boolean; moving: boolean }) {
  const canvas = useRef<HTMLCanvasElement>(null)
  const heading = useRef<HTMLHeadingElement>(null)
  const water = useRef<HTMLDivElement>(null)
  const scene = useRef<WaterScene | null>(null)
  const latest = useRef({ night, moving })
  const [ready, setReady] = useState(false)

  useEffect(() => {
    let current = true
    const start = async () => {
      if (!canvas.current || !heading.current || !water.current || !document.fonts) return
      // The letters are drawn once, so their font has to be there first.
      const { fontWeight, fontFamily } = getComputedStyle(heading.current)
      await document.fonts.load(`${fontWeight} 100px ${fontFamily}`, 'FINGO').catch(() => {})
      if (!current || !canvas.current || !heading.current || !water.current) return
      try {
        const layout = { heading: heading.current, water: water.current }
        scene.current = new WaterScene(canvas.current, layout, () => setReady(false))
        scene.current.setNight(latest.current.night, false)
        scene.current.setMoving(latest.current.moving)
        setReady(true)
      } catch (error) {
        console.warn('The water animation is off:', error)
      }
    }
    void start()
    return () => {
      current = false
      scene.current?.destroy()
      scene.current = null
    }
  }, [])

  useEffect(() => {
    latest.current.night = night
    scene.current?.setNight(night, true)
  }, [night])

  useEffect(() => {
    latest.current.moving = moving
    scene.current?.setMoving(moving)
  }, [moving])

  return { canvas, heading, water, ready }
}
