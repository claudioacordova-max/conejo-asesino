import { create } from 'zustand'
import { allyHooks } from '../game/ally'
import { BATTERY } from '../game/battery'
import { debugLog } from '../game/debug'
import { HIDE_SPOTS, lineOfSight, type Point } from '../game/level'
import { packHooks } from '../game/pack'
import { brains, guardNoise, modeHooks, type CreatureName, type Pace } from '../game/perception'
import { playerPosition } from '../game/senses'
import { useGame } from '../game/store'
import {
  CREATURE_STEP_RANGE,
  MUFFLE,
  PANNER,
  STEP_PROFILES,
  VOICE_PITCH,
  distanceGain,
  stepProfile,
  takeVoice,
  voiceFor,
  type VoiceMemory,
} from './cues'
import { effectsGain, masterGain, musicGain, parseMix, step10, type Mix } from './mix'
import { MUSIC, playStep } from './music'
import * as S from './sounds'

// Sound engine: one Web Audio context, created and resumed on the first touch or key (mobile browsers require a
// gesture), suspended while paused or while the tab is hidden. Every sound is synthesised (sounds.ts). Guard sounds
// play straight to the mix; creature sounds go through a PannerNode at the creature, heard from the camera, and are
// muffled when a wall stands between the creature and the guard.
//
//   bus:  sounds -> sfx -> compressor -> effects (volume) -> master (volume) -> speakers
//         ambience ---------------------------^                ^
//         music -> music (volume) ------------------------------^

export type SoundId =
  | 'paso-sigilo'
  | 'paso-caminar'
  | 'paso-correr'
  | 'paso-criatura'
  | 'sospecha'
  | 'deteccion'
  | 'aviso'
  | 'herida'
  | 'tajo'
  | 'golpe'
  | 'escritorio'
  | 'armario-entra'
  | 'armario-sale'
  | 'llave'
  | 'cuchillo'
  | 'linterna-on'
  | 'linterna-off'
  | 'pila'
  | 'pila-baja'
  | 'pila-agotada'
  | 'aliado-zarpazo'
  | 'aliado-embestida'
  | 'portazo'
  | 'golpe-puerta'

type PlayArgs = { pitch: number; running: boolean; level: number }
type SoundDef = {
  label: string
  positional: boolean // creature sounds: placed in 3D
  peak: number // approximate peak gain, for the developer mode readout
  play: (k: S.Kit, out: AudioNode, t: number, a: PlayArgs) => void
}

export const SOUNDS: Record<SoundId, SoundDef> = {
  'paso-sigilo': { label: 'paso sigilo', positional: false, peak: STEP_PROFILES.sigilo.gain, play: (k, o, t) => S.footstep(k, o, t, STEP_PROFILES.sigilo) },
  'paso-caminar': { label: 'paso caminar', positional: false, peak: STEP_PROFILES.caminar.gain, play: (k, o, t) => S.footstep(k, o, t, STEP_PROFILES.caminar) },
  'paso-correr': { label: 'paso correr', positional: false, peak: STEP_PROFILES.correr.gain, play: (k, o, t) => S.footstep(k, o, t, STEP_PROFILES.correr) },
  'paso-criatura': { label: 'paso criatura', positional: true, peak: 0.3, play: (k, o, t, a) => S.creatureStep(k, o, t, a.pitch, a.running) },
  sospecha: { label: 'sospecha', positional: true, peak: 0.4, play: (k, o, t, a) => S.suspicion(k, o, t, a.pitch) },
  deteccion: { label: 'detección', positional: true, peak: 0.5, play: (k, o, t, a) => S.detection(k, o, t, a.pitch) },
  aviso: { label: 'aviso a la manada', positional: true, peak: 0.3, play: (k, o, t, a) => S.packCall(k, o, t, a.pitch) },
  herida: { label: 'acierto y aturdido', positional: true, peak: 0.8, play: (k, o, t, a) => S.hurt(k, o, t, a.pitch) },
  tajo: { label: 'estocada', positional: false, peak: 0.6, play: (k, o, t) => S.slash(k, o, t) },
  golpe: { label: 'golpe (atrapado)', positional: false, peak: 1, play: (k, o, t) => S.blow(k, o, t) },
  escritorio: { label: 'escritorio', positional: false, peak: 0.25, play: (k, o, t) => S.desk(k, o, t) },
  'armario-entra': { label: 'armario, entrar', positional: false, peak: 0.5, play: (k, o, t) => S.wardrobeIn(k, o, t) },
  'armario-sale': { label: 'armario, salir', positional: false, peak: 0.35, play: (k, o, t) => S.wardrobeOut(k, o, t) },
  llave: { label: 'llave', positional: false, peak: 0.2, play: (k, o, t) => S.keys(k, o, t) },
  cuchillo: { label: 'cuchillo', positional: false, peak: 0.3, play: (k, o, t) => S.knife(k, o, t) },
  'linterna-on': { label: 'linterna, encender', positional: false, peak: 0.32, play: (k, o, t) => S.flashlightClick(k, o, t, true) },
  'linterna-off': { label: 'linterna, apagar', positional: false, peak: 0.32, play: (k, o, t) => S.flashlightClick(k, o, t, false) },
  pila: { label: 'pila, recoger', positional: false, peak: 0.26, play: (k, o, t) => S.battery(k, o, t) },
  'pila-baja': { label: 'batería baja', positional: false, peak: 0.1, play: (k, o, t) => S.batteryLow(k, o, t) },
  'pila-agotada': { label: 'batería agotada', positional: false, peak: 0.12, play: (k, o, t) => S.batteryDead(k, o, t) },
  // The ally's blow (stage 17): built from the existing synths, nothing that sounds like a creature noticing the
  // guard. The enemy's fall is its own «herida» voice (it plays when the creature goes down).
  'aliado-zarpazo': { label: 'aliado, zarpazo', positional: true, peak: 0.6, play: (k, o, t) => S.slash(k, o, t + 0.12) },
  'aliado-embestida': {
    label: 'aliado, embestida',
    positional: true,
    peak: 0.4,
    play: (k, o, t) => {
      // Three quick, heavy cardboard steps, then the rush of air at the impact.
      for (const [dt, p] of [
        [0, 0.8],
        [0.13, 0.75],
        [0.24, 0.7],
      ])
        S.creatureStep(k, o, t + dt, p, true)
      S.slash(k, o, t + 0.36)
    },
  },
  // The endings (stage 20): the main door slamming shut on the creatures, and their blows on it, fading.
  portazo: { label: 'portazo (victoria)', positional: false, peak: 1, play: (k, o, t) => S.doorSlam(k, o, t) },
  'golpe-puerta': { label: 'golpes en la puerta', positional: false, peak: 0.6, play: (k, o, t, a) => S.doorKnock(k, o, t, a.level) },
}

const AMBIENCE_LEVEL = 0.05 // building hum and fluorescent buzz: well under the sneaking steps' peak
const STORAGE_KEY = 'conejo-asesino:sonido'

// ---- Settings (three volumes and the silence toggle, kept in the browser; src/audio/mix.ts) ----------------------

type SoundSettings = Mix & {
  setVolume: (v: number) => void
  toggleMute: () => void
  setMusic: (v: number) => void
  setEffects: (v: number) => void
}

function loadSettings(): Mix {
  try {
    return parseMix(JSON.parse(localStorage.getItem(STORAGE_KEY) ?? 'null'))
  } catch {
    return parseMix(null) // storage blocked or corrupt: defaults
  }
}

export const useSound = create<SoundSettings>()((set) => ({
  ...loadSettings(),
  setVolume: (v) => set({ volume: step10(v), muted: false }),
  toggleMute: () => set((s) => ({ muted: !s.muted })),
  setMusic: (v) => set({ music: step10(v) }),
  setEffects: (v) => set({ effects: step10(v) }),
}))

// ---- Developer readout ---------------------------------------------------------------------------------------------

export type SoundLog = { id: SoundId; label: string; origin: string; gain: number; dist: number | null; muffled: boolean; at: number }

export const audioState = {
  last: null as SoundLog | null, // any sound, steps included
  recent: [] as SoundLog[], // newest first, without footsteps
  stepTimes: [] as number[], // ms, the guard's recent footsteps
  stepPace: 'quieto' as Pace,
  creatureSteps: 0,
}

/** The guard's footsteps per second over the last 2 s. */
export function stepRate(): number {
  const now = performance.now()
  return audioState.stepTimes.filter((t) => now - t < 2000).length / 2
}

export function contextState(): string {
  return ctx ? ctx.state : 'sin crear (falta tocar la pantalla)'
}

// ---- Context ---------------------------------------------------------------------------------------------------------

let ctx: AudioContext | null = null
let kit: S.Kit | null = null
let sfx: GainNode | null = null
let master: GainNode | null = null
let effectsBus: GainNode | null = null
let musicBus: GainNode | null = null
let ambience: GainNode | null = null
const listener = { x: 0, y: 1.5, z: 0, fx: 0, fz: -1 }
const voiceMemory: VoiceMemory = {}

function createContext() {
  const AC = window.AudioContext ?? (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext
  if (!AC) return
  const c = new AC({ latencyHint: 'interactive' })
  ctx = c
  const buffer = c.createBuffer(1, c.sampleRate * 2, c.sampleRate)
  const data = buffer.getChannelData(0)
  for (let i = 0; i < data.length; i++) data[i] = Math.random() * 2 - 1
  kit = { c, noise: buffer }
  const mix = useSound.getState()
  master = new GainNode(c, { gain: masterGain(mix) })
  master.connect(c.destination)
  effectsBus = new GainNode(c, { gain: effectsGain(mix) })
  effectsBus.connect(master)
  musicBus = new GainNode(c, { gain: musicGain(mix) })
  musicBus.connect(master)
  const comp = new DynamicsCompressorNode(c, { threshold: -14, knee: 8, ratio: 4, attack: 0.003, release: 0.2 })
  comp.connect(effectsBus)
  sfx = new GainNode(c, { gain: 1 })
  sfx.connect(comp)
  ambience = startAmbience(kit, effectsBus)
  // iOS: a silent one-sample buffer played inside the gesture fully unlocks output.
  const silent = new AudioBufferSourceNode(c, { buffer: c.createBuffer(1, 1, c.sampleRate) })
  silent.connect(c.destination)
  silent.start()
  updateAmbience()
}

/** Faint building tone: mains hum, a fluorescent buzz that wavers, and a low room rumble. Runs while unlocked. */
function startAmbience(k: S.Kit, dest: AudioNode): GainNode {
  const c = k.c
  const amb = new GainNode(c, { gain: 0 })
  amb.connect(dest)
  const sources: AudioScheduledSourceNode[] = []
  for (const [hz, g] of [
    [50, 0.45],
    [100, 0.3],
  ] as const) {
    const gn = new GainNode(c, { gain: g })
    gn.connect(amb)
    const o = new OscillatorNode(c, { type: 'sine', frequency: hz })
    o.connect(gn)
    sources.push(o)
  }
  const buzzGain = new GainNode(c, { gain: 0.05 })
  buzzGain.connect(amb)
  const buzzFilter = new BiquadFilterNode(c, { type: 'bandpass', frequency: 2400, Q: 2 })
  buzzFilter.connect(buzzGain)
  const buzz = new OscillatorNode(c, { type: 'sawtooth', frequency: 120 })
  buzz.connect(buzzFilter)
  const flicker = new GainNode(c, { gain: 0.03 })
  flicker.connect(buzzGain.gain)
  const flickerOsc = new OscillatorNode(c, { type: 'sine', frequency: 0.23 })
  flickerOsc.connect(flicker)
  const roomGain = new GainNode(c, { gain: 0.6 })
  roomGain.connect(amb)
  const roomFilter = new BiquadFilterNode(c, { type: 'lowpass', frequency: 260 })
  roomFilter.connect(roomGain)
  const room = new AudioBufferSourceNode(c, { buffer: k.noise, loop: true })
  room.connect(roomFilter)
  sources.push(buzz, flickerOsc, room)
  for (const n of sources) n.start(c.currentTime)
  return amb
}

/** Resumes or suspends the context: suspended while paused or while the tab is hidden. */
function applyRunState() {
  if (!ctx) return
  const want = !document.hidden && useGame.getState().screen !== 'paused'
  if (want && ctx.state !== 'running') ctx.resume().catch(() => {})
  else if (!want && ctx.state === 'running') ctx.suspend().catch(() => {})
}

function updateAmbience() {
  if (!ctx || !ambience) return
  const s = useGame.getState()
  const on = s.phase === 'inside' && s.outcome === null && (s.screen === 'playing' || s.screen === 'paused')
  ambience.gain.setTargetAtTime(on ? AMBIENCE_LEVEL : 0, ctx.currentTime, on ? 1.2 : 0.3)
}

function unlock() {
  if (!ctx) createContext()
  applyRunState()
}

/** The camera is the listener: creature sounds pan by where they are on screen. Called every frame. */
export function setListener(x: number, y: number, z: number, fx: number, fy: number, fz: number) {
  listener.x = x
  listener.y = y
  listener.z = z
  const len = Math.hypot(fx, fz) || 1
  listener.fx = fx / len
  listener.fz = fz / len
  if (!ctx || ctx.state !== 'running') return
  const L = ctx.listener
  if (L.positionX) {
    L.positionX.value = x
    L.positionY.value = y
    L.positionZ.value = z
    L.forwardX.value = fx
    L.forwardY.value = fy
    L.forwardZ.value = fz
    L.upX.value = 0
    L.upY.value = 1
    L.upZ.value = 0
  } else {
    L.setPosition(x, y, z)
    L.setOrientation(fx, fy, fz, 0, 1, 0)
  }
}

/** A point `side` metres to the camera's right of the guard and `ahead` metres in front (developer mode tests). */
export function nearGuard(side: number, ahead: number): Point {
  return {
    x: playerPosition.x - listener.fz * side + listener.fx * ahead,
    z: playerPosition.z + listener.fx * side + listener.fz * ahead,
  }
}

// ---- Playing -------------------------------------------------------------------------------------------------------

type PlayOptions = { at?: Point; creature?: CreatureName; running?: boolean; origin?: string; level?: number }

/** Plays a sound now. Returns false when the context is not running (locked, paused or hidden): nothing is queued. */
export function playSound(id: SoundId, o: PlayOptions = {}): boolean {
  const def = SOUNDS[id]
  const c = ctx
  if (!c || !kit || !sfx || c.state !== 'running') return false
  const t = c.currentTime + 0.005
  let out: AudioNode = sfx
  let dist: number | null = null
  let muffled = false
  let gain = def.peak
  if (def.positional && o.at) {
    dist = Math.hypot(o.at.x - listener.x, o.at.z - listener.z)
    gain *= distanceGain(dist)
    muffled = !lineOfSight(playerPosition, o.at)
    if (muffled) {
      const g = new GainNode(c, { gain: MUFFLE.gain })
      g.connect(out)
      const f = new BiquadFilterNode(c, { type: 'lowpass', frequency: MUFFLE.freq })
      f.connect(g)
      out = f
      gain *= MUFFLE.gain
    }
    const p = new PannerNode(c, {
      panningModel: 'equalpower',
      distanceModel: 'inverse',
      ...PANNER,
      positionX: o.at.x,
      positionY: 1.2,
      positionZ: o.at.z,
    })
    p.connect(out)
    out = p
  }
  def.play(kit, out, t, { pitch: o.creature ? VOICE_PITCH[o.creature] : 1, running: o.running ?? false, level: o.level ?? 1 })

  const log: SoundLog = {
    id,
    label: def.label,
    origin: o.origin ?? (o.creature ?? 'guardia'),
    gain: gain * masterGain(useSound.getState()) * effectsGain(useSound.getState()),
    dist,
    muffled,
    at: useGame.getState().elapsed,
  }
  audioState.last = log
  if (!id.startsWith('paso')) {
    audioState.recent.unshift(log)
    if (audioState.recent.length > 8) audioState.recent.pop()
    debugLog(log.at, () => `sonido: ${def.label} (${log.origin}${dist !== null ? `, ${dist.toFixed(1)} m` : ''}${muffled ? ', tras pared' : ''})`)
  }
  return true
}

/** One of the guard's footsteps (called on each half cycle of the walk or run clip). */
export function guardStep() {
  const pace = guardNoise.pace
  audioState.stepPace = pace
  if (!stepProfile(pace)) return
  if (playSound(`paso-${pace}` as SoundId)) {
    const now = performance.now()
    audioState.stepTimes.push(now)
    while (audioState.stepTimes.length && now - audioState.stepTimes[0] > 3000) audioState.stepTimes.shift()
  }
}

/** One of a creature's footsteps, only when it is close to the guard. */
export function creatureStep(name: CreatureName, at: Point, running: boolean) {
  if (!ctx) return
  if (Math.hypot(at.x - playerPosition.x, at.z - playerPosition.z) > CREATURE_STEP_RANGE) return
  if (playSound('paso-criatura', { at, creature: name, running })) audioState.creatureSteps++
}

// ---- Music (the victory dance) -------------------------------------------------------------------------------------
// One clock: the AudioContext's. The music's position drives the dance (game/ending.ts advanceEnding); without a running
// context (no gesture yet, suspended) there is no position and the dance runs on the render clock. Muted, the context
// still runs: the music is silent through its own or the general volume and still keeps the time.

let music: { gain: GainNode; origin: number; next: number; timer: ReturnType<typeof setInterval> } | null = null
const LOOKAHEAD = 0.12 // s of notes scheduled ahead

/** Starts the music at position `from` (s since the pick-up bar started). Restarts it if it was playing. */
export function startMusic(from: number): boolean {
  stopMusic()
  const c = ctx
  if (!c || !kit || !musicBus || c.state !== 'running') return false
  const k = kit
  const g = new GainNode(c, { gain: MUSIC.level })
  g.connect(musicBus)
  const begin = c.currentTime + 0.03
  const origin = begin - Math.max(0, from)
  const m = { gain: g, origin, next: Math.ceil((begin - origin) / MUSIC.step - 1e-6), timer: 0 as unknown as ReturnType<typeof setInterval> }
  const pump = () => {
    if (c.state !== 'running') return
    const horizon = c.currentTime + LOOKAHEAD
    for (;;) {
      const at = m.origin + m.next * MUSIC.step
      if (at > horizon) break
      if (at >= c.currentTime - 0.005) playStep(k, g, m.next, Math.max(at, c.currentTime))
      m.next++
    }
  }
  m.timer = setInterval(pump, 25)
  music = m
  pump()
  debugLog(useGame.getState().elapsed, () => `música: empieza en ${from.toFixed(2)} s`)
  return true
}

export function stopMusic() {
  if (!music) return
  clearInterval(music.timer)
  const g = music.gain
  if (ctx) {
    g.gain.setTargetAtTime(0, ctx.currentTime, 0.04)
    setTimeout(() => g.disconnect(), 400)
  } else g.disconnect()
  music = null
}

/** The music's position (s since the pick-up bar started) on the AudioContext clock, or null without running audio. */
export function musicPosition(): number | null {
  if (!music || !ctx || ctx.state !== 'running') return null
  return Math.max(0, ctx.currentTime - music.origin)
}

export const musicPlaying = () => music !== null
export const audioRunning = () => !!ctx && ctx.state === 'running'

// ---- Wiring --------------------------------------------------------------------------------------------------------

let installed = false
const CALL_COOLDOWN = 6 // s between two calls of the same creature
const lastCall: Partial<Record<CreatureName, number>> = {}
function takeCall(name: CreatureName, now: number) {
  const last = lastCall[name]
  if (last !== undefined && now >= last && now - last < CALL_COOLDOWN) return false
  lastCall[name] = now
  return true
}
let lowWarnAt = -Infinity // elapsed time of the last low-battery buzz

/** Installs the unlock gesture, pause and visibility handling, and the game event sounds. Call once at start-up. */
export function initAudio() {
  if (installed || typeof window === 'undefined') return
  installed = true
  for (const type of ['pointerdown', 'touchend', 'keydown'] as const)
    window.addEventListener(type, unlock, { capture: true, passive: true })
  document.addEventListener('visibilitychange', applyRunState)

  useSound.subscribe((s) => {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify({ volume: s.volume, muted: s.muted, music: s.music, effects: s.effects }))
    } catch {
      // storage blocked: the setting lasts this session only
    }
    if (!ctx) return
    master?.gain.setTargetAtTime(masterGain(s), ctx.currentTime, 0.03)
    effectsBus?.gain.setTargetAtTime(effectsGain(s), ctx.currentTime, 0.03)
    musicBus?.gain.setTargetAtTime(musicGain(s), ctx.currentTime, 0.03)
  })

  // Creature voices: on alert-mode changes, at most once per cooldown (cues.ts).
  // Creatures pulled into a hunt by the pack's call stay quiet: only the one that saw the guard shrieks.
  modeHooks.onChange = (name, from, to, b, now) => {
    if (modeHooks.quiet) return
    const voice = voiceFor(from, to)
    if (!voice || !takeVoice(voiceMemory, name, voice, now)) return
    playSound(voice, { at: { x: b.x, z: b.z }, creature: name })
  }
  // The call to the pack: a howl right after the shriek, when there is someone awake to hear it.
  packHooks.onShout = (name, at, now) => {
    const others = (Object.keys(brains) as CreatureName[]).some(
      (n) => n !== name && brains[n] && brains[n].mode !== 'sleep' && brains[n].mode !== 'stun',
    )
    if (others && takeCall(name, now)) playSound('aviso', { at, creature: name })
  }
  // The ally's blow (game/ally.ts): the swipe or the charge, from where it stands.
  allyHooks.onStrike = (kind, at) => {
    playSound(kind === 'zorro' ? 'aliado-zarpazo' : 'aliado-embestida', { at, origin: kind })
  }

  // Game events from the store.
  useGame.subscribe((s, prev) => {
    if (s.screen !== prev.screen) applyRunState()
    updateAmbience()
    // The music stops on leaving the ending: a new run or the title.
    if (s.run !== prev.run || (s.screen === 'title' && prev.screen !== 'title')) stopMusic()
    if (s.run !== prev.run) {
      for (const k of Object.keys(voiceMemory)) delete voiceMemory[k as CreatureName]
      for (const k of Object.keys(lastCall)) delete lastCall[k as CreatureName]
    }
    if (s.hasKey && !prev.hasKey) playSound('llave')
    if (s.hasKnife && !prev.hasKnife) playSound('cuchillo')
    // Not when a new run or the title screen switches it back on. Run dry: the bulb dies instead of a click.
    const sameRun = s.run === prev.run && s.screen !== 'title'
    if (s.flashlightOn !== prev.flashlightOn && sameRun) {
      if (!s.flashlightOn && s.battery <= 0 && prev.battery > 0) playSound('pila-agotada')
      else playSound(s.flashlightOn ? 'linterna-on' : 'linterna-off')
    }
    // A battery picked up, or a spare put in when the charge was out.
    // Also the ally's battery reaching the guard (stage 19).
    if (sameRun && (s.cellsTaken.length > prev.cellsTaken.length || s.spareCells < prev.spareCells || (s.allyGave && !prev.allyGave)))
      playSound('pila')
    // Low battery: a short buzz when the charge falls under the threshold, then now and then while the light is on.
    if (s.run !== prev.run) lowWarnAt = -Infinity
    const low = s.flashlightOn && s.battery > 0 && s.battery < BATTERY.low && s.screen === 'playing'
    if (low && (prev.battery >= BATTERY.low || s.elapsed - lowWarnAt >= BATTERY.warnEvery)) {
      lowWarnAt = s.elapsed
      playSound('pila-baja')
    }
    // Not on a new run or on leaving to the title, which also clear the hiding place.
    if (s.hiddenIn !== prev.hiddenIn && s.run === prev.run && s.screen !== 'title') {
      const spot = HIDE_SPOTS[s.hiddenIn ?? prev.hiddenIn!]
      if (spot) {
        const entering = s.hiddenIn !== null
        playSound(spot.kind === 'armario' ? (entering ? 'armario-entra' : 'armario-sale') : 'escritorio', {
          origin: `guardia, ${entering ? 'entra' : 'sale'}`,
        })
      }
    }
    if (s.stabAt !== prev.stabAt && s.stabAt > -Infinity) playSound('tajo')
    if (s.outcome === 'caught' && prev.outcome !== 'caught') playSound('golpe', { origin: s.caughtBy ?? 'criatura' })
  })
}
