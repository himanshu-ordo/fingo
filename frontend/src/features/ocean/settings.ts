import { create } from 'zustand'

const KEYS = { night: 'fingo-night', paused: 'fingo-paused' } as const

interface OceanSettings {
  night: boolean
  paused: boolean
  set: (name: keyof typeof KEYS, value: boolean) => void
}

/** How the sea looks and whether it moves. Shared by every page and kept between visits. */
export const useOceanSettings = create<OceanSettings>()((set) => ({
  night: localStorage.getItem(KEYS.night) === 'yes',
  paused: localStorage.getItem(KEYS.paused) === 'yes',
  set: (name, value) => {
    localStorage.setItem(KEYS[name], value ? 'yes' : 'no')
    set({ [name]: value })
  },
}))
