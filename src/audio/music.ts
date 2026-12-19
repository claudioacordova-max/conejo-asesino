import type { Kit } from './sounds'

// The victory funk (stage 20): short and original, 120 bpm, synthesised like every other sound. One bar of pick-up
// (the guard's dance_intro, 2 s) and then 8 bars in a loop (16 s = two turns of the 8 s dance) with no cut: drums,
// bass, a muted «chicken scratch» rhythm guitar and simple brass stabs. Steps are sixteenth notes (0.125 s).
//
// The pattern is plain data (`stepNotes`, tested in node); `playStep` turns one step into Web Audio nodes at time t.

export const MUSIC = {
  bpm: 120,
  step: 60 / 120 / 4, // s per sixteenth
  introSteps: 16, // one bar of pick-up
  loopSteps: 128, // 8 bars
  level: 0.5, // the music's share of the mix, under the master volume
}

// Chords per bar of the loop: root (bass, Hz) and the guitar/brass voicing (Hz).
const E1 = 41.2
const CHORDS = {
  Em9: { root: E1 * 2, voice: [329.6, 392.0, 493.9, 587.3, 740.0] }, // E G B D F#
  A9: { root: 55.0, voice: [277.2, 392.0, 493.9, 659.3] }, // C# G B E
  C9: { root: 65.41, voice: [329.6, 466.2, 587.3, 659.3] }, // E Bb D E
  B7: { root: 61.74, voice: [311.1, 440.0, 493.9, 740.0] }, // D# A B F#
}
type Chord = keyof typeof CHORDS
const BARS: Chord[] = ['Em9', 'Em9', 'A9', 'Em9', 'Em9', 'Em9', 'C9', 'B7']

export type StepNotes = {
  kick: number // 0 = none, else velocity 0..1
  snare: number
  hat: number
  openHat: boolean
  bass: number | null // semitones above the bar's root, or null
  bassVel: number
  scratch: number // muted guitar scratch velocity
  stab: number // guitar chord stab velocity
  brass: number // brass stab velocity
  chord: Chord
}

const BASS: Record<number, [number, number]> = {
  // step: [semitones, velocity] — syncopated, octave jumps, the seventh before the turn
  0: [0, 1],
  3: [0, 0.7],
  4: [12, 0.85],
  7: [0, 0.6],
  10: [10, 0.8],
  11: [12, 0.7],
  14: [7, 0.75],
  15: [10, 0.6],
}

/** What plays on step n (n counts from the start of the pick-up bar). */
export function stepNotes(n: number): StepNotes {
  const none: StepNotes = { kick: 0, snare: 0, hat: 0, openHat: false, bass: null, bassVel: 0, scratch: 0, stab: 0, brass: 0, chord: 'Em9' }
  if (n < MUSIC.introSteps) {
    // Pick-up: a kick and a brass hit on the one, then a snare roll that builds into the loop.
    const s = n
    return {
      ...none,
      kick: s === 0 || s === 8 ? 1 : 0,
      brass: s === 0 ? 0.9 : 0,
      snare: s >= 8 ? 0.25 + ((s - 8) / 7) * 0.65 : 0,
      hat: s < 8 && s % 2 === 0 ? 0.4 : 0,
      bass: s === 0 ? 0 : null,
      bassVel: s === 0 ? 1 : 0,
    }
  }
  const m = (n - MUSIC.introSteps) % MUSIC.loopSteps
  const bar = Math.floor(m / 16)
  const s = m % 16
  const chord = BARS[bar]
  const last = bar === 7
  const b = BASS[s]
  return {
    chord,
    kick: s === 0 ? 1 : s === 6 || s === 10 ? 0.8 : last && s === 13 ? 0.7 : 0,
    snare: s === 4 || s === 12 ? 1 : s === 7 || s === 9 || s === 15 ? 0.18 : last && s >= 13 ? 0.5 : 0,
    hat: s % 2 === 0 ? (s % 4 === 0 ? 0.55 : 0.4) : bar % 4 === 3 && s >= 12 ? 0.3 : 0,
    openHat: s === 14 && bar % 2 === 0,
    bass: b ? b[0] : null,
    bassVel: b ? b[1] : 0,
    stab: s === 2 || s === 10 ? 0.9 : s === 5 || s === 13 ? 0.55 : 0,
    scratch: s % 2 === 1 && s !== 5 && s !== 13 ? 0.5 : 0,
    brass: (bar % 2 === 1 && (s === 14 || s === 15)) || (last && s === 12) ? (s === 15 ? 1 : 0.8) : 0,
  }
}

// ---- Synths ------------------------------------------------------------------------------------------------------

const EPS = 0.0001
function env(p: AudioParam, t: number, a: number, peak: number, d: number) {
  p.setValueAtTime(EPS, t)
  p.exponentialRampToValueAtTime(Math.max(peak, EPS * 2), t + a)
  p.exponentialRampToValueAtTime(EPS, t + a + d)
}
const gain = (c: AudioContext, to: AudioNode) => {
  const g = new GainNode(c, { gain: 0 })
  g.connect(to)
  return g
}
const filter = (c: AudioContext, to: AudioNode, type: BiquadFilterType, f: number, Q = 0.7) => {
  const n = new BiquadFilterNode(c, { type, frequency: f, Q })
  n.connect(to)
  return n
}
function tone(c: AudioContext, to: AudioNode, type: OscillatorType, f: number, t: number, dur: number, detune = 0) {
  const o = new OscillatorNode(c, { type, frequency: f, detune })
  o.connect(to)
  o.start(t)
  o.stop(t + dur)
  return o
}
function hiss(k: Kit, to: AudioNode, t: number, dur: number) {
  const s = new AudioBufferSourceNode(k.c, { buffer: k.noise })
  s.connect(to)
  s.start(t, Math.random() * (k.noise.duration - dur - 0.05))
  s.stop(t + dur)
}

function kick(k: Kit, out: AudioNode, t: number, v: number) {
  const g = gain(k.c, out)
  env(g.gain, t, 0.003, 0.95 * v, 0.28)
  const o = tone(k.c, g, 'sine', 150, t, 0.32)
  o.frequency.setValueAtTime(150, t)
  o.frequency.exponentialRampToValueAtTime(48, t + 0.12)
}
function snare(k: Kit, out: AudioNode, t: number, v: number) {
  const bp = filter(k.c, out, 'bandpass', 1900, 0.8)
  const g = gain(k.c, bp)
  env(g.gain, t, 0.002, 0.55 * v, 0.14)
  hiss(k, g, t, 0.18)
  const b = gain(k.c, out)
  env(b.gain, t, 0.002, 0.3 * v, 0.07)
  tone(k.c, b, 'triangle', 190, t, 0.1)
}
function hat(k: Kit, out: AudioNode, t: number, v: number, open: boolean) {
  const hp = filter(k.c, out, 'highpass', 7500, 0.7)
  const g = gain(k.c, hp)
  env(g.gain, t, 0.001, 0.22 * v, open ? 0.22 : 0.035)
  hiss(k, g, t, open ? 0.26 : 0.06)
}
function bass(k: Kit, out: AudioNode, t: number, hz: number, v: number) {
  const lp = filter(k.c, out, 'lowpass', 900, 4)
  lp.frequency.setValueAtTime(1100, t)
  lp.frequency.exponentialRampToValueAtTime(260, t + 0.16)
  const g = gain(k.c, lp)
  env(g.gain, t, 0.005, 0.5 * v, 0.2)
  tone(k.c, g, 'sawtooth', hz, t, 0.24)
  tone(k.c, g, 'square', hz / 2, t, 0.24)
}
function guitar(k: Kit, out: AudioNode, t: number, voice: number[], v: number, muted: boolean) {
  const bp = filter(k.c, out, 'bandpass', muted ? 2400 : 1500, muted ? 1.6 : 1.1)
  const g = gain(k.c, bp)
  env(g.gain, t, 0.002, (muted ? 0.08 : 0.12) * v, muted ? 0.025 : 0.07)
  if (muted) hiss(k, g, t, 0.05)
  for (const hz of voice) tone(k.c, g, 'sawtooth', hz, t, muted ? 0.05 : 0.11, (Math.random() - 0.5) * 12)
}
function brass(k: Kit, out: AudioNode, t: number, voice: number[], v: number) {
  const lp = filter(k.c, out, 'lowpass', 700, 1.2)
  lp.frequency.setValueAtTime(700, t)
  lp.frequency.exponentialRampToValueAtTime(3200, t + 0.04)
  lp.frequency.exponentialRampToValueAtTime(900, t + 0.2)
  const g = gain(k.c, lp)
  env(g.gain, t, 0.02, 0.13 * v, 0.2)
  for (const hz of voice.slice(0, 3)) {
    tone(k.c, g, 'sawtooth', hz / 2, t, 0.26, -6)
    tone(k.c, g, 'sawtooth', hz / 2, t, 0.26, 6)
  }
}

/** Schedules step n at time t into `out`. */
export function playStep(k: Kit, out: AudioNode, n: number, t: number) {
  const s = stepNotes(n)
  const ch = CHORDS[s.chord]
  if (s.kick) kick(k, out, t, s.kick)
  if (s.snare) snare(k, out, t, s.snare)
  if (s.hat) hat(k, out, t, s.hat, s.openHat)
  if (s.bass !== null) bass(k, out, t, ch.root * Math.pow(2, s.bass / 12), s.bassVel)
  if (s.stab) guitar(k, out, t, ch.voice, s.stab, false)
  if (s.scratch) guitar(k, out, t, ch.voice, s.scratch, true)
  if (s.brass) brass(k, out, t, ch.voice, s.brass)
}
