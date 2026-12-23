// The three volumes of the mix (pure: no Web Audio, no store), kept in the browser under one key.
//   general: everything (with its silence toggle) · music: the victory dance's music · effects: every other sound,
//   the building's hum included.

export type Mix = { volume: number; muted: boolean; music: number; effects: number }

export const DEFAULT_MIX: Mix = { volume: 0.8, muted: false, music: 0.8, effects: 1 }

/** 0..1 in steps of 10 %. */
export const step10 = (v: number) => Math.round(Math.min(1, Math.max(0, v)) * 10) / 10

const level = (v: unknown, fallback: number) => (typeof v === 'number' && Number.isFinite(v) ? step10(v) : fallback)

/** Reads a stored mix. Older saves had only the general volume and silence: the other two take their defaults. */
export function parseMix(raw: unknown): Mix {
  if (!raw || typeof raw !== 'object') return { ...DEFAULT_MIX }
  const r = raw as Record<string, unknown>
  return {
    volume: level(r.volume, DEFAULT_MIX.volume),
    muted: typeof r.muted === 'boolean' ? r.muted : DEFAULT_MIX.muted,
    music: level(r.music, DEFAULT_MIX.music),
    effects: level(r.effects, DEFAULT_MIX.effects),
  }
}

/** A slider position as a gain: squared so the steps feel even to the ear. */
const curve = (v: number) => v * v

export const masterGain = (m: Pick<Mix, 'volume' | 'muted'>) => (m.muted ? 0 : curve(m.volume))
export const musicGain = (m: Pick<Mix, 'music'>) => curve(m.music)
export const effectsGain = (m: Pick<Mix, 'effects'>) => curve(m.effects)
