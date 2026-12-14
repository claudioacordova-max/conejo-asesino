// Hook for the developer mode (src/dev/, ?dev in the URL). Game code reports notable events here; nothing listens
// unless the developer mode is on, so the cost in a normal run is a null check.
export type DebugEvent = { t: number; text: string }

/** Developer mode: on with ?dev in the URL, in production too. */
export const devEnabled = typeof location !== 'undefined' && new URLSearchParams(location.search).has('dev')

export const debug: { onEvent: ((e: DebugEvent) => void) | null } = { onEvent: null }

/** Reports an event at elapsed time `t`. Pass a function to build the text only when someone listens. */
export function debugLog(t: number, text: string | (() => string)) {
  if (debug.onEvent) debug.onEvent({ t, text: typeof text === 'function' ? text() : text })
}
