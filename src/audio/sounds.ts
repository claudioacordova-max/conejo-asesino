import { vary, type StepProfile } from './cues'

// Synthesised sound recipes (no audio files: filtered noise, envelopes and oscillators). Each recipe schedules its
// nodes at time `t` into `out`; the nodes end on their own and are garbage-collected.

export type Kit = { c: AudioContext; noise: AudioBuffer }

const EPS = 0.0001

/** Attack-decay envelope on a gain param: silence -> peak in `attack` s -> silence after `decay` s more. */
function ad(p: AudioParam, t: number, attack: number, peak: number, decay: number) {
  p.setValueAtTime(EPS, t)
  p.exponentialRampToValueAtTime(Math.max(peak, EPS * 2), t + attack)
  p.exponentialRampToValueAtTime(EPS, t + attack + decay)
}

function gainNode(c: AudioContext, dest: AudioNode, value = 0) {
  const g = new GainNode(c, { gain: value })
  g.connect(dest)
  return g
}

function filterNode(c: AudioContext, dest: AudioNode, type: BiquadFilterType, frequency: number, Q = 0.7) {
  const f = new BiquadFilterNode(c, { type, frequency, Q })
  f.connect(dest)
  return f
}

/** A slice of the shared white-noise buffer from a random offset. */
function noise(k: Kit, dest: AudioNode, t: number, dur: number, rate = 1) {
  const s = new AudioBufferSourceNode(k.c, { buffer: k.noise, playbackRate: rate })
  s.connect(dest)
  s.start(t, Math.random() * Math.max(0, k.noise.duration - dur * rate - 0.05))
  s.stop(t + dur)
  return s
}

function osc(c: AudioContext, dest: AudioNode, type: OscillatorType, freq: number, t: number, dur: number) {
  const o = new OscillatorNode(c, { type, frequency: freq })
  o.connect(dest)
  o.start(t)
  o.stop(t + dur)
  return o
}

/** A sine LFO scaled by `depth`; connect the returned node to the params it modulates. */
function lfo(c: AudioContext, freq: number, depth: number, t: number, dur: number) {
  const d = new GainNode(c, { gain: depth })
  osc(c, d, 'sine', freq, t, dur)
  return d
}

/** A low sine that drops in pitch: the body of a footstep, a knock or a blow. */
function thump(k: Kit, out: AudioNode, t: number, hz: number, peak: number, decay: number) {
  const g = gainNode(k.c, out)
  ad(g.gain, t, 0.004, peak, decay)
  const o = osc(k.c, g, 'sine', hz, t, decay + 0.05)
  o.frequency.setValueAtTime(hz, t)
  o.frequency.exponentialRampToValueAtTime(hz * 0.5, t + decay)
}

/** Crumpling cardboard: a few tiny random noise crackles (the creatures are made of paper and cardboard). */
function crunch(k: Kit, out: AudioNode, t: number, peak: number, span: number, count: number, freq = 2600) {
  const f = filterNode(k.c, out, 'bandpass', freq, 1.2)
  for (let i = 0; i < count; i++) {
    const at = t + Math.random() * span
    const g = gainNode(k.c, f)
    ad(g.gain, at, 0.002, peak * vary(0.4), 0.012 + Math.random() * 0.03)
    noise(k, g, at, 0.06)
  }
}

/** Soft cloth or body rustle: a bandpassed noise with a few swells. */
function rustle(k: Kit, out: AudioNode, t: number, dur: number, peak: number, freq = 900) {
  const f = filterNode(k.c, out, 'bandpass', freq * vary(0.15), 0.8)
  const g = gainNode(k.c, f)
  g.gain.setValueAtTime(EPS, t)
  const swells = 3 + Math.floor(Math.random() * 2)
  for (let i = 0; i < swells; i++) {
    const a = t + (dur * i) / swells
    g.gain.exponentialRampToValueAtTime(peak * vary(0.35), a + (dur / swells) * 0.4)
    g.gain.exponentialRampToValueAtTime(peak * 0.15, a + dur / swells)
  }
  g.gain.exponentialRampToValueAtTime(EPS, t + dur + 0.05)
  noise(k, g, t, dur + 0.1)
}

/** A wooden door creak: a slow click train (sawtooth at a few dozen Hz) through two resonant band-passes. */
function creak(k: Kit, out: AudioNode, t: number, dur: number, peak: number) {
  const g = gainNode(k.c, out)
  g.gain.setValueAtTime(EPS, t)
  g.gain.exponentialRampToValueAtTime(peak, t + dur * 0.25)
  g.gain.setValueAtTime(peak, t + dur * 0.7)
  g.gain.exponentialRampToValueAtTime(EPS, t + dur)
  const a = filterNode(k.c, g, 'bandpass', 1100 * vary(0.1), 9)
  const b = filterNode(k.c, g, 'bandpass', 2350 * vary(0.1), 12)
  const o = new OscillatorNode(k.c, { type: 'sawtooth', frequency: 30 })
  o.connect(a)
  o.connect(b)
  const base = 28 * vary(0.15)
  o.frequency.setValueAtTime(base, t)
  o.frequency.linearRampToValueAtTime(base * 2, t + dur * 0.45)
  o.frequency.linearRampToValueAtTime(base * 1.3, t + dur)
  o.start(t)
  o.stop(t + dur + 0.05)
}

// ---- Recipes -------------------------------------------------------------------------------------------------------

/** One of the guard's footsteps at a pace's profile, with a little random variation. */
export function footstep(k: Kit, out: AudioNode, t: number, p: StepProfile) {
  const gain = p.gain * vary(0.2)
  const f = filterNode(k.c, out, p.filter, p.freq * vary(0.15), p.filter === 'bandpass' ? 0.9 : 0.7)
  const g = gainNode(k.c, f)
  ad(g.gain, t, p.attack, gain, p.decay * vary(0.2))
  noise(k, g, t, p.attack + p.decay + 0.1)
  if (p.thump > 0) thump(k, out, t, p.thumpHz * vary(0.1), gain * p.thump, 0.09)
  if (p.toe > 0) {
    const at = t + 0.035 * vary(0.3)
    const g2 = gainNode(k.c, f)
    ad(g2.gain, at, 0.002, gain * p.toe, 0.04)
    noise(k, g2, at, 0.08)
  }
}

/** A creature's footstep: a papery cardboard scuff; the deeper the voice, the heavier the thud. */
export function creatureStep(k: Kit, out: AudioNode, t: number, pitch: number, running: boolean) {
  const gain = (running ? 0.4 : 0.25) * vary(0.2)
  const f = filterNode(k.c, out, 'bandpass', 900 * pitch * vary(0.15), 1)
  const g = gainNode(k.c, f)
  ad(g.gain, t, 0.006, gain, 0.08)
  noise(k, g, t, 0.15)
  thump(k, out, t, 70 / Math.sqrt(pitch), gain * (pitch < 0.8 ? 1.2 : 0.5), 0.1)
}

/** Suspicion: two sniffs and a low, uneasy murmur, pitched per creature. */
export function suspicion(k: Kit, out: AudioNode, t: number, pitch: number) {
  const c = k.c
  // Sniffs: short rising inhalations of band-passed noise.
  for (const at of [t, t + 0.2 * vary(0.15)]) {
    const f = filterNode(c, out, 'bandpass', 1500 * Math.sqrt(pitch) * vary(0.1), 2.2)
    const g = gainNode(c, f)
    g.gain.setValueAtTime(EPS, at)
    g.gain.exponentialRampToValueAtTime(0.35, at + 0.1)
    g.gain.exponentialRampToValueAtTime(EPS, at + 0.15)
    noise(k, g, at, 0.2)
  }
  // Murmur: two detuned saws through a resonant low-pass, with a slow vibrato and a rough tremolo.
  const start = t + 0.45
  const dur = 1.1
  const amp = gainNode(c, out)
  amp.gain.setValueAtTime(EPS, start)
  amp.gain.exponentialRampToValueAtTime(0.4, start + 0.18)
  amp.gain.setValueAtTime(0.4, start + dur * 0.6)
  amp.gain.exponentialRampToValueAtTime(EPS, start + dur)
  const trem = gainNode(c, amp, 0.7)
  lfo(c, 11 * vary(0.2), 0.3, start, dur).connect(trem.gain)
  const lp = filterNode(c, trem, 'lowpass', 420 * pitch, 5)
  const f0 = 58 * pitch * vary(0.08)
  const vibDepth = lfo(c, 4.5, f0 * 0.06, start, dur)
  for (const ratio of [1, 1.51]) {
    const o = osc(c, lp, 'sawtooth', f0 * ratio, start, dur)
    o.frequency.setValueAtTime(f0 * ratio, start)
    o.frequency.linearRampToValueAtTime(f0 * ratio * 0.88, start + dur) // falls a little: a questioning growl
    vibDepth.connect(o.frequency)
  }
}

const curves = new Map<number, Float32Array<ArrayBuffer>>()
/** A tanh distortion curve (cached per drive). */
function distortion(drive: number) {
  let curve = curves.get(drive)
  if (!curve) {
    curve = new Float32Array(1024)
    for (let i = 0; i < curve.length; i++) {
      const x = (i / (curve.length - 1)) * 2 - 1
      curve[i] = Math.tanh(x * drive)
    }
    curves.set(drive, curve)
  }
  return curve
}

/** Detection: a short, aggressive distorted shriek, pitched per creature (the bear's sounds like a roar). */
export function detection(k: Kit, out: AudioNode, t: number, pitch: number) {
  const c = k.c
  const dur = 0.6
  const amp = gainNode(c, out)
  amp.gain.setValueAtTime(EPS, t)
  amp.gain.exponentialRampToValueAtTime(0.5, t + 0.012)
  amp.gain.setValueAtTime(0.5, t + 0.3)
  amp.gain.exponentialRampToValueAtTime(EPS, t + dur)
  const hp = filterNode(c, amp, 'highpass', 220 * pitch, 0.7)
  const shaper = new WaveShaperNode(c, { curve: distortion(4), oversample: 'none' })
  shaper.connect(hp)
  const pre = new GainNode(c, { gain: 0.6 })
  pre.connect(shaper)
  const f0 = 520 * pitch * vary(0.06)
  // Roughness: a fast vibrato shared by both oscillators.
  const roughDepth = lfo(c, 27 * vary(0.2), f0 * 0.05, t, dur)
  for (const [type, detune] of [
    ['sawtooth', 0],
    ['square', 35],
  ] as [OscillatorType, number][]) {
    const o = osc(c, pre, type, f0 * 0.7, t, dur)
    o.detune.value = detune
    o.frequency.setValueAtTime(f0 * 0.7, t)
    o.frequency.exponentialRampToValueAtTime(f0 * 1.15, t + 0.08)
    o.frequency.exponentialRampToValueAtTime(f0 * 0.78, t + dur)
    roughDepth.connect(o.frequency)
  }
  // Breath on top.
  const f = filterNode(c, amp, 'bandpass', 2800 * Math.sqrt(pitch), 1)
  const g = gainNode(c, f)
  ad(g.gain, t, 0.01, 0.35, 0.4)
  noise(k, g, t, 0.5)
}

/**
 * The call to the pack (stage 15), right after the detection shriek: a long howl that rises and falls twice, hoarse
 * and hollow (two detuned saws through a sweeping vowel band-pass). It tells the player that all of them know now.
 */
export function packCall(k: Kit, out: AudioNode, t: number, pitch: number) {
  const c = k.c
  const start = t + 0.5 // after the shriek
  const dur = 1.25
  const amp = gainNode(c, out)
  amp.gain.setValueAtTime(EPS, start)
  amp.gain.exponentialRampToValueAtTime(0.3, start + 0.15)
  amp.gain.setValueAtTime(0.3, start + 0.45)
  amp.gain.exponentialRampToValueAtTime(0.12, start + 0.6)
  amp.gain.exponentialRampToValueAtTime(0.26, start + 0.75)
  amp.gain.exponentialRampToValueAtTime(EPS, start + dur)
  const vowel = filterNode(c, amp, 'bandpass', 700 * pitch, 3)
  vowel.frequency.setValueAtTime(500 * pitch, start)
  vowel.frequency.linearRampToValueAtTime(1100 * pitch, start + 0.35)
  vowel.frequency.linearRampToValueAtTime(600 * pitch, start + 0.6)
  vowel.frequency.linearRampToValueAtTime(1000 * pitch, start + 0.85)
  vowel.frequency.linearRampToValueAtTime(450 * pitch, start + dur)
  const shaper = new WaveShaperNode(c, { curve: distortion(2), oversample: 'none' })
  shaper.connect(vowel)
  const f0 = 190 * pitch * vary(0.06)
  const vib = lfo(c, 6 * vary(0.2), f0 * 0.03, start, dur)
  for (const ratio of [1, 1.007]) {
    const o = osc(c, shaper, 'sawtooth', f0 * ratio, start, dur)
    o.frequency.setValueAtTime(f0 * ratio * 0.8, start)
    o.frequency.exponentialRampToValueAtTime(f0 * ratio * 1.25, start + 0.35)
    o.frequency.exponentialRampToValueAtTime(f0 * ratio * 0.95, start + 0.6)
    o.frequency.exponentialRampToValueAtTime(f0 * ratio * 1.15, start + 0.85)
    o.frequency.exponentialRampToValueAtTime(f0 * ratio * 0.7, start + dur)
    vib.connect(o.frequency)
  }
  // Breath under it.
  const f = filterNode(c, out, 'bandpass', 1800 * Math.sqrt(pitch), 0.9)
  const g = gainNode(c, f)
  ad(g.gain, start, 0.08, 0.12, dur * 0.8)
  noise(k, g, start, dur)
}

/** Stabbed: a wet-ish blow, cardboard crumpling and a falling groan. */
export function hurt(k: Kit, out: AudioNode, t: number, pitch: number) {
  const c = k.c
  thump(k, out, t, 140, 0.8, 0.16)
  crunch(k, out, t, 0.5, 0.18, 7)
  const start = t + 0.08
  const dur = 0.7
  const g = gainNode(c, out)
  g.gain.setValueAtTime(EPS, start)
  g.gain.exponentialRampToValueAtTime(0.32, start + 0.05)
  g.gain.exponentialRampToValueAtTime(EPS, start + dur)
  const lp = filterNode(c, g, 'lowpass', 1100 * pitch, 3)
  const o = osc(c, lp, 'sawtooth', 200 * pitch, start, dur)
  o.frequency.setValueAtTime(200 * pitch, start)
  o.frequency.exponentialRampToValueAtTime(85 * pitch, start + dur)
}

/** The guard's stab: a fast whoosh of noise sweeping up through a band-pass. */
export function slash(k: Kit, out: AudioNode, t: number) {
  const f = filterNode(k.c, out, 'bandpass', 600, 1.6)
  f.frequency.setValueAtTime(600 * vary(0.1), t)
  f.frequency.exponentialRampToValueAtTime(3800 * vary(0.1), t + 0.09)
  f.frequency.exponentialRampToValueAtTime(1500, t + 0.2)
  const g = gainNode(k.c, f)
  ad(g.gain, t, 0.05, 0.6, 0.15)
  noise(k, g, t, 0.25)
}

/** Caught: a heavy blow, crumpling, and a low dissonant stinger that fades out. */
export function blow(k: Kit, out: AudioNode, t: number) {
  const c = k.c
  thump(k, out, t, 95, 1, 0.35)
  const f = filterNode(c, out, 'lowpass', 700, 0.7)
  const g = gainNode(c, f)
  ad(g.gain, t, 0.003, 0.7, 0.22)
  noise(k, g, t, 0.3)
  crunch(k, out, t, 0.45, 0.25, 9, 1800)
  const sting = gainNode(c, out)
  sting.gain.setValueAtTime(EPS, t)
  sting.gain.exponentialRampToValueAtTime(0.22, t + 0.15)
  sting.gain.exponentialRampToValueAtTime(EPS, t + 2.2)
  const lp = filterNode(c, sting, 'lowpass', 300, 2)
  lp.frequency.setValueAtTime(300, t)
  lp.frequency.exponentialRampToValueAtTime(1400, t + 0.6)
  lp.frequency.exponentialRampToValueAtTime(250, t + 2.2)
  for (const hz of [55, 58.3, 82.4, 116.5]) osc(c, lp, 'sawtooth', hz, t, 2.3)
}

/** Crawling under a desk or out of it: a rustle and a light knock on the wood. */
export function desk(k: Kit, out: AudioNode, t: number) {
  rustle(k, out, t, 0.4, 0.22, 800)
  thump(k, out, t + 0.12 * vary(0.3), 230, 0.25, 0.06)
}

/** Getting into a wardrobe: the door creaks open, clothes rustle, the door knocks shut. */
export function wardrobeIn(k: Kit, out: AudioNode, t: number) {
  creak(k, out, t, 0.5 * vary(0.15), 0.35)
  rustle(k, out, t + 0.3, 0.35, 0.2, 1000)
  thump(k, out, t + 0.75, 160, 0.5, 0.1)
  const f = filterNode(k.c, out, 'lowpass', 1600, 0.7)
  const g = gainNode(k.c, f)
  ad(g.gain, t + 0.75, 0.002, 0.3, 0.05)
  noise(k, g, t + 0.75, 0.1)
}

/** Getting out of a wardrobe: the latch clicks, the door creaks open, a rustle. */
export function wardrobeOut(k: Kit, out: AudioNode, t: number) {
  const f = filterNode(k.c, out, 'highpass', 2500, 0.7)
  const g = gainNode(k.c, f)
  ad(g.gain, t, 0.001, 0.3, 0.02)
  noise(k, g, t, 0.05)
  creak(k, out, t + 0.05, 0.6 * vary(0.15), 0.35)
  rustle(k, out, t + 0.25, 0.3, 0.18, 1000)
}

/** Picking up the key: a small metallic jingle of inharmonic partials. */
export function keys(k: Kit, out: AudioNode, t: number) {
  for (const at of [t, t + 0.07 * vary(0.2), t + 0.17 * vary(0.2)]) {
    for (let i = 0; i < 3; i++) {
      const g = gainNode(k.c, out)
      ad(g.gain, at, 0.002, 0.07 * vary(0.3), 0.22 * vary(0.3))
      osc(k.c, g, 'sine', 2300 + Math.random() * 3000, at, 0.3)
    }
    const f = filterNode(k.c, out, 'highpass', 5000, 0.7)
    const g = gainNode(k.c, f)
    ad(g.gain, at, 0.001, 0.12, 0.02)
    noise(k, g, at, 0.04)
  }
}

/** Picking up the knife: a metallic «shing» (sweeping hiss plus ringing partials). */
export function knife(k: Kit, out: AudioNode, t: number) {
  const f = filterNode(k.c, out, 'bandpass', 4500, 3)
  f.frequency.setValueAtTime(4000, t)
  f.frequency.exponentialRampToValueAtTime(8500, t + 0.35)
  const g = gainNode(k.c, f)
  ad(g.gain, t, 0.03, 0.3, 0.35)
  noise(k, g, t, 0.45)
  for (const hz of [3150, 4870, 6720]) {
    const p = gainNode(k.c, out)
    ad(p.gain, t + 0.02, 0.003, 0.05, 0.7)
    osc(k.c, p, 'sine', hz * vary(0.02), t, 0.8)
  }
}

/**
 * Picking up a battery: the cell knocks against the guard's hand (a small hollow tock), then slides into the
 * flashlight with a scrape and a spring click, and a soft metallic tick of the contact.
 */
export function battery(k: Kit, out: AudioNode, t: number) {
  thump(k, out, t, 420 * vary(0.05), 0.16, 0.05)
  const scrape = filterNode(k.c, out, 'bandpass', 2200, 1.5)
  scrape.frequency.setValueAtTime(1600, t + 0.06)
  scrape.frequency.exponentialRampToValueAtTime(3200, t + 0.2)
  const g = gainNode(k.c, scrape)
  ad(g.gain, t + 0.06, 0.04, 0.1, 0.12)
  noise(k, g, t + 0.06, 0.2)
  const click = filterNode(k.c, out, 'bandpass', 3800 * vary(0.05), 5)
  const g2 = gainNode(k.c, click)
  ad(g2.gain, t + 0.22, 0.001, 0.26, 0.02)
  noise(k, g2, t + 0.22, 0.03)
  const tick = gainNode(k.c, out)
  ad(tick.gain, t + 0.23, 0.002, 0.04, 0.2)
  osc(k.c, tick, 'sine', 2900 * vary(0.03), t + 0.22, 0.3)
}

/**
 * Low battery: the flashlight's bulb buzzing and crackling for a moment (a filament about to go). A faint mains-like
 * buzz through a band-pass, with a few dry crackles on top. Subtle: under the walking steps.
 */
export function batteryLow(k: Kit, out: AudioNode, t: number) {
  const dur = 0.55 * vary(0.15)
  const band = filterNode(k.c, out, 'bandpass', 1500, 2.5)
  const g = gainNode(k.c, band)
  g.gain.setValueAtTime(EPS, t)
  g.gain.exponentialRampToValueAtTime(0.07, t + 0.05)
  g.gain.setValueAtTime(0.07, t + dur * 0.6)
  g.gain.exponentialRampToValueAtTime(EPS, t + dur)
  const o = osc(k.c, g, 'sawtooth', 100, t, dur + 0.05)
  const wobble = lfo(k.c, 9, 14, t, dur)
  wobble.connect(o.frequency)
  crunch(k, out, t + 0.04, 0.1, dur * 0.8, 6, 4200)
}

/** The flashlight dying: a last crackle and a falling buzz as the filament goes out. */
export function batteryDead(k: Kit, out: AudioNode, t: number) {
  crunch(k, out, t, 0.12, 0.12, 5, 4000)
  const band = filterNode(k.c, out, 'bandpass', 1300, 2)
  const g = gainNode(k.c, band)
  ad(g.gain, t, 0.02, 0.08, 0.35)
  const o = osc(k.c, g, 'sawtooth', 110, t, 0.45)
  o.frequency.setValueAtTime(110, t)
  o.frequency.exponentialRampToValueAtTime(45, t + 0.4)
}

/**
 * The flashlight switch: a short plastic click (a bright tick, then the slider's softer tock). Switching on ends a
 * little higher than switching off, so the ear can tell which way it went.
 */
export function flashlightClick(k: Kit, out: AudioNode, t: number, on: boolean) {
  const tick = filterNode(k.c, out, 'bandpass', (on ? 3600 : 3000) * vary(0.05), 4)
  const g1 = gainNode(k.c, tick)
  ad(g1.gain, t, 0.001, 0.32, 0.018)
  noise(k, g1, t, 0.03)
  const at = t + 0.028
  const tock = filterNode(k.c, out, 'bandpass', (on ? 1900 : 1500) * vary(0.05), 3)
  const g2 = gainNode(k.c, tock)
  ad(g2.gain, at, 0.001, 0.2, 0.03)
  noise(k, g2, at, 0.04)
  const body = gainNode(k.c, out)
  ad(body.gain, t, 0.001, 0.05, 0.04)
  osc(k.c, body, 'triangle', on ? 950 : 780, t, 0.06)
}

/** The main door slamming shut (victory): a heavy low boom, the wood's crack and a rattle of the leaves. */
export function doorSlam(k: Kit, out: AudioNode, t: number) {
  const c = k.c
  thump(k, out, t, 70, 1, 0.55)
  thump(k, out, t + 0.012, 140, 0.5, 0.18)
  const crack = filterNode(c, out, 'bandpass', 1400, 0.9)
  const g = gainNode(c, crack)
  ad(g.gain, t, 0.002, 0.8, 0.12)
  noise(k, g, t, 0.2)
  const body = filterNode(c, out, 'lowpass', 380, 0.8)
  const gb = gainNode(c, body)
  ad(gb.gain, t, 0.004, 0.6, 0.7)
  noise(k, gb, t, 0.8)
  // The leaves rattle in their frame.
  for (let i = 0; i < 5; i++) {
    const at = t + 0.09 + i * 0.045 + Math.random() * 0.015
    const r = filterNode(c, out, 'bandpass', 900 * vary(0.2), 3)
    const gr = gainNode(c, r)
    ad(gr.gain, at, 0.002, 0.25 * (1 - i / 6), 0.035)
    noise(k, gr, at, 0.06)
  }
}

/** A creature's blow on the shut door, from inside: a muffled wooden knock. `level` 0..1 for the fading series. */
export function doorKnock(k: Kit, out: AudioNode, t: number, level: number) {
  const c = k.c
  const lp = filterNode(c, out, 'lowpass', 600, 0.7)
  thump(k, lp, t, 85 * vary(0.08), 0.9 * level, 0.25)
  const g = gainNode(c, lp)
  ad(g.gain, t, 0.003, 0.5 * level, 0.09)
  noise(k, g, t, 0.14)
  crunch(k, lp, t, 0.2 * level, 0.08, 3, 1500)
}
