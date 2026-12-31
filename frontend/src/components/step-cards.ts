export const HEADER = 52 // How much of a finished card shows behind the one in front.
export const OPEN = 148

/** Room for all cards at any moment, so that the page does not jump as they move. */
export const pileHeight = (steps: number) => (steps - 1) * (HEADER + 8) + OPEN + 12

export const formatSeconds = (seconds: number) =>
  seconds < 60 ? `${seconds.toFixed(1)}s` : `${Math.floor(seconds / 60)}m ${Math.floor(seconds % 60)}s`
