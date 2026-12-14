import type { CreatureName, Mode, Pace } from '../game/perception'

// Which sound plays when, and how loud: the pure part of the sound engine (no Web Audio, testable in node).
// GAME.md, «Sin ayudas en pantalla»: the player reads their own noise from the footsteps and the creatures' state from
// their voices, so these choices are the only feedback there is.

// ---- Footsteps -----------------------------------------------------------------------------------------------------

/**
 * Whether a looping clip crossed a half cycle between two phases (0..1): one footstep per half cycle of `walk` or
 * `run`, so the steps follow the animation's real cadence (its timeScale follows the ground speed).
 */
export function crossedHalf(prev: number, cur: number): boolean {
  return Math.floor(prev * 2) % 2 !== Math.floor(cur * 2) % 2
}

/** Phase (0..1) of a looping clip at `time` seconds. */
export function clipPhase(time: number, duration: number): number {
  if (!(duration > 0)) return 0
  const p = (time % duration) / duration
  return p < 0 ? p + 1 : p
}

/** How a footstep sounds at each pace (perception.ts thresholds decide the pace). */
export type StepProfile = {
  gain: number // peak of the whole step
  filter: 'bandpass' | 'lowpass' // bandpass: a soft scuff; lowpass: a heel strike
  freq: number // Hz, filter centre or cut-off
  attack: number // s
  decay: number // s
  thump: number // 0..1 of gain: the low body of the heel strike
  thumpHz: number
  toe: number // 0..1 of gain: a second, smaller tap right after (running)
}

export const STEP_PROFILES: Record<Exclude<Pace, 'quieto'>, StepProfile> = {
  // Sneaking: almost inaudible, a soft rub of the sole.
  sigilo: { gain: 0.045, filter: 'bandpass', freq: 2200, attack: 0.04, decay: 0.14, thump: 0, thumpHz: 0, toe: 0 },
  // Walking: clear steps.
  caminar: { gain: 0.32, filter: 'lowpass', freq: 1300, attack: 0.004, decay: 0.09, thump: 0.55, thumpHz: 85, toe: 0 },
  // Running: loud, bright, quick slaps with a toe tap.
  correr: { gain: 0.7, filter: 'lowpass', freq: 2800, attack: 0.002, decay: 0.07, thump: 0.9, thumpHz: 100, toe: 0.35 },
}

export function stepProfile(pace: Pace): StepProfile | null {
  return pace === 'quieto' ? null : STEP_PROFILES[pace]
}

/** A random factor in [1 - amount, 1 + amount] so repeated sounds never match exactly. */
export function vary(amount: number, rnd: () => number = Math.random): number {
  return 1 + (rnd() * 2 - 1) * amount
}

// ---- Creature voices -----------------------------------------------------------------------------------------------

export type Voice = 'sospecha' | 'deteccion' | 'herida'

/**
 * The voice a creature makes when its alert mode changes, if any:
 *   into suspicion (from patrol, search or getting up) -> a low murmur and sniffing: «it heard or glimpsed you»
 *   into a hunt, or going to pull the guard out -> a short aggressive shriek: «it saw you»
 *   stabbed -> a groan
 */
export function voiceFor(from: Mode, to: Mode): Voice | null {
  if (from === to) return null
  if (to === 'stun') return 'herida'
  if (to === 'hunt' || to === 'reveal') return from === 'hunt' || from === 'reveal' ? null : 'deteccion'
  if (to === 'suspect') return from === 'patrol' || from === 'search' || from === 'stun' ? 'sospecha' : null
  return null
}

/** Minimum seconds between two voices of the same kind from the same creature, so flip-flops do not spam. */
export const VOICE_COOLDOWN: Record<Voice, number> = { sospecha: 4, deteccion: 2.5, herida: 0 }

export type VoiceMemory = Partial<Record<CreatureName, Partial<Record<Voice, number>>>>

/** Whether the voice may play at elapsed time `now`; records it when it does. */
export function takeVoice(mem: VoiceMemory, name: CreatureName, voice: Voice, now: number): boolean {
  const own = (mem[name] ??= {})
  const last = own[voice]
  if (last !== undefined && now - last < VOICE_COOLDOWN[voice] && now >= last) return false
  own[voice] = now
  return true
}

/** Voice pitch per creature: the rabbit in the middle, the cat high and shrill, the bear deep. */
export const VOICE_PITCH: Record<CreatureName, number> = { conejo: 1, gato: 1.45, oso: 0.55 }

/** Creature footsteps are heard only this close (m), so three creatures never swamp the guard's own steps. */
export const CREATURE_STEP_RANGE = 9

// ---- Positional sound ----------------------------------------------------------------------------------------------

/** PannerNode settings shared by every positional sound (inverse distance model). */
export const PANNER = { refDistance: 2, rolloffFactor: 1.3, maxDistance: 40 }

/** The panner's distance gain at d metres (Web Audio's inverse model), for the developer mode readout. */
export function distanceGain(d: number): number {
  const { refDistance: r, rolloffFactor: k, maxDistance: m } = PANNER
  const dd = Math.min(Math.max(d, r), m)
  return r / (r + k * (dd - r))
}

/** Behind a wall a sound is muffled (low-pass) and a little quieter. */
export const MUFFLE = { freq: 700, gain: 0.7 }
