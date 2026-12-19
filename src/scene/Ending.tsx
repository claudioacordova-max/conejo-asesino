import { useFrame } from '@react-three/fiber'
import { useEffect, useMemo, useRef } from 'react'
import {
  AdditiveBlending,
  BoxGeometry,
  CircleGeometry,
  Group,
  MeshBasicMaterial,
  MeshStandardMaterial,
  PlaneGeometry,
  type PerspectiveCamera,
} from 'three'
import { create } from 'zustand'
import { audioRunning, musicPlaying, musicPosition, playSound, startMusic, stopMusic } from '../audio/engine'
import { ally } from '../game/ally'
import { debugLog } from '../game/debug'
import {
  VICTORY,
  WINDOW,
  advanceEnding,
  defeatCamera,
  defeatPhase,
  doorEyes,
  ending,
  endingFx,
  freeCameraNear,
  fxAt,
  resetEnding,
  startDefeat,
  startVictory,
  uiFlags,
  victoryCamera,
  victoryPhase,
  type DefeatPhase,
  type EndKind,
  type VictoryPhase,
} from '../game/ending'
import { ENTRANCE } from '../game/level'
import type { CreatureName } from '../game/perception'
import { creatures, playerPosition } from '../game/senses'
import { useGame } from '../game/store'
import { glowTexture } from './textures'

// The endings in the scene (game/ending.ts has the phases, times and paths). Mounted first in the canvas, so each
// frame it advances the ending's clock, sets the camera and the scene's changes (endingFx) before the guard, the
// creatures and the ally read them. It also draws the eyes behind the main door's glass and the ally's window.
// Everything goes back on a new run or on leaving to the title (resetEnding, the store's run counter).

type EndingUi = {
  kind: EndKind | null
  phase: VictoryPhase | DefeatPhase | null
  cinematic: boolean
  skipHint: boolean
  title: boolean
  panel: boolean
  buttons: boolean
}
const NO_UI: EndingUi = { kind: null, phase: null, cinematic: false, skipHint: false, title: false, panel: false, buttons: false }
/** What the interface shows of the ending (src/ui/EndingUi.tsx); updated only when something changes. */
export const useEndingUi = create<EndingUi>(() => NO_UI)

/** The ally helped this run: it knocked an enemy down or gave the guard its battery. */
export const allyHelped = () => ally.hits > 0 || useGame.getState().allyGave

// The panel takes one side: the picture moves the other way, so the guard is never under it (landscape only).
const SHIFT_NDC = { victoria: 0.36, derrota: 0.3 }

const reducedQuery = typeof window !== 'undefined' && window.matchMedia ? window.matchMedia('(prefers-reduced-motion: reduce)') : null

// The eyes behind the door glass: in front of the shut leaves' outer face, one pair per creature.
const DOOR_Z = ENTRANCE.innerZ + 0.06 + 0.035 + 0.012
const DOOR_EYES: { name: CreatureName; x: number; y: number; gap: number; w: number; h: number }[] = [
  { name: 'conejo', x: -1.2, y: 1.97, gap: 0.2, w: 0.08, h: 0.034 },
  { name: 'oso', x: -0.73, y: 1.86, gap: 0.3, w: 0.1, h: 0.045 },
  { name: 'gato', x: 1.02, y: 1.92, gap: 0.21, w: 0.058, h: 0.054 },
]
const EYE = { color: '#ff5a3a', core: 0.85, halo: 0.22 }

export default function Ending() {
  const lastSerial = useRef(ending.serial)
  const shifted = useRef(0)
  const eyes = useRef<Group>(null)
  const win = useRef<Group>(null)

  const eyeMats = useMemo(
    () => ({
      core: new MeshBasicMaterial({ color: EYE.color, transparent: true, opacity: 0, fog: false, depthWrite: false }),
      halo: new MeshBasicMaterial({
        map: glowTexture(),
        color: EYE.color,
        transparent: true,
        opacity: 0,
        blending: AdditiveBlending,
        fog: false,
        depthWrite: false,
      }),
    }),
    [],
  )
  const winMats = useMemo(
    () => ({
      glow: new MeshBasicMaterial({ color: '#ffcf8f', transparent: true, opacity: 0.32, fog: false, depthWrite: false }),
      sill: new MeshStandardMaterial({ color: '#57524a', roughness: 0.95 }),
      frame: new MeshStandardMaterial({ color: '#1a1714', roughness: 0.8 }),
    }),
    [],
  )
  const geos = useMemo(
    () => ({
      eye: new PlaneGeometry(1, 1),
      round: new CircleGeometry(0.5, 14),
      glow: new PlaneGeometry(1.5, WINDOW.top - WINDOW.sill),
      sill: new BoxGeometry(1.8, WINDOW.sill - 3.2 + 0.05, 0.7),
      bar: new BoxGeometry(0.08, WINDOW.top - WINDOW.sill + 0.1, 0.06),
      lintel: new BoxGeometry(1.7, 0.1, 0.12),
    }),
    [],
  )

  // Leaving the page or a hot reload: nothing of the ending stays.
  useEffect(
    () => () => {
      resetEnding()
      stopMusic()
    },
    [],
  )

  useFrame(({ camera, size }, rawDelta) => {
    const s = useGame.getState()
    const cam = camera as PerspectiveCamera

    // Start or leave the ending with the run's outcome.
    if (s.outcome === 'won' && ending.kind !== 'victoria') {
      ending.reduced = !!reducedQuery?.matches
      startVictory(playerPosition)
      debugLog(s.elapsed, () => 'final: victoria')
    } else if (s.outcome === 'caught' && ending.kind !== 'derrota') {
      ending.reduced = !!reducedQuery?.matches
      const by = (s.caughtBy ?? 'conejo') as CreatureName
      const c = creatures[by] ?? playerPosition
      // Pulled out of a hiding place: the camera was inside it; start from a free third-person view instead.
      const cam0 =
        s.revealedSpot !== null
          ? freeCameraNear(playerPosition, { x: c.x, z: c.z })
          : { x: cam.position.x, y: cam.position.y, z: cam.position.z }
      startDefeat(by, playerPosition, { x: c.x, z: c.z }, cam0)
      debugLog(s.elapsed, () => `final: derrota (${by})`)
    } else if (s.outcome === null && ending.kind) {
      resetEnding()
      stopMusic()
    }

    if (!ending.kind) {
      if (shifted.current !== 0) {
        cam.filmOffset = 0
        cam.updateProjectionMatrix()
        shifted.current = 0
      }
      if (eyes.current) eyes.current.visible = false
      if (win.current) win.current.visible = false
      if (useEndingUi.getState().kind !== null) useEndingUi.setState(NO_UI)
      return
    }

    // The clock: the music's (AudioContext) during the intro and the dance when it plays, the render clock otherwise.
    const before = ending.t
    const skipped = ending.serial !== lastSerial.current
    lastSerial.current = ending.serial
    if (ending.kind === 'victoria') {
      if (skipped && musicPlaying()) startMusic(ending.t - VICTORY.intro) // re-aligned on the dance's frame 0
      if (ending.t >= VICTORY.intro && !musicPlaying() && audioRunning()) startMusic(ending.t - VICTORY.intro)
    }
    advanceEnding(rawDelta, ending.kind === 'victoria' ? musicPosition() : null)
    const t = ending.t

    // Sounds on their moments (not when a skip jumped over them).
    if (ending.kind === 'victoria' && !skipped) {
      if (before < VICTORY.slam && t >= VICTORY.slam) playSound('portazo', { origin: 'puerta principal' })
      for (const [at, level] of VICTORY.knocks)
        if (before < at && t >= at) playSound('golpe-puerta', { origin: 'tras la puerta', level })
    }

    // Camera.
    const shot = ending.kind === 'victoria' ? victoryCamera(t) : defeatCamera(t, ending.plan!)
    cam.position.set(shot.pos.x, shot.pos.y, shot.pos.z)
    cam.lookAt(shot.look.x, shot.look.y, shot.look.z)
    const aspect = size.width / Math.max(1, size.height)
    const ndc = aspect > 1.1 ? shot.shift * SHIFT_NDC[ending.kind] : 0
    // three.js moves the frustum's left edge by near · filmOffset / filmWidth: this puts the look point `ndc` left of
    // the centre (the panel is on the right).
    const film = ndc * cam.getFilmWidth() * Math.tan((cam.fov * Math.PI) / 360) * aspect
    if (Math.abs(film - shifted.current) > 1e-4) {
      cam.filmOffset = film
      cam.updateProjectionMatrix()
      shifted.current = film
    }

    // The scene's changes.
    Object.assign(endingFx, fxAt(ending.kind, t, ending.plan))

    // Eyes behind the door glass, and the ally's window.
    const victory = ending.kind === 'victoria'
    if (eyes.current) {
      const e = doorEyes(t)
      eyes.current.visible = victory && e.on > 0
      eyeMats.core.opacity = EYE.core * e.on
      eyeMats.halo.opacity = EYE.halo * e.on
      eyes.current.children.forEach((pair, i) => {
        const d = DOOR_EYES[i]
        const k = i === 1 ? -1 : 1 // they do not all sway the same way
        pair.position.set(d.x + e.dx * k, d.y + e.dy, DOOR_Z)
      })
    }
    if (win.current) win.current.visible = victory && t >= VICTORY.building && allyHelped()

    // The interface.
    const flags = uiFlags(ending.kind, t)
    const phase = ending.kind === 'victoria' ? victoryPhase(t) : defeatPhase(t)
    const ui = useEndingUi.getState()
    if (
      ui.kind !== ending.kind ||
      ui.phase !== phase ||
      ui.cinematic !== flags.cinematic ||
      ui.skipHint !== flags.skipHint ||
      ui.title !== flags.title ||
      ui.panel !== flags.panel ||
      ui.buttons !== flags.buttons
    )
      useEndingUi.setState({ kind: ending.kind, phase, ...flags })
  })

  return (
    <>
      <group ref={eyes} visible={false}>
        {DOOR_EYES.map((d) => (
          <group key={d.name}>
            {[-1, 1].map((side) => (
              <group key={side} position={[(side * d.gap) / 2, 0, 0]}>
                <mesh geometry={geos.eye} material={eyeMats.halo} scale={[d.w * 3.2, d.h * 3.8, 1]} renderOrder={2} />
                <mesh geometry={d.name === 'conejo' ? geos.eye : geos.round} material={eyeMats.core} scale={[d.w, d.h, 1]} position={[0, 0, 0.002]} renderOrder={2} />
              </group>
            ))}
          </group>
        ))}
      </group>
      <group ref={win} visible={false} position={[WINDOW.x, 0, 0]}>
        <mesh geometry={geos.glow} material={winMats.glow} position={[0, (WINDOW.sill + WINDOW.top) / 2, 0.03]} />
        <mesh geometry={geos.sill} material={winMats.sill} position={[0, (WINDOW.sill + 3.2) / 2, 0.35]} />
        <mesh geometry={geos.bar} material={winMats.frame} position={[-0.78, (WINDOW.sill + WINDOW.top) / 2, 0.05]} />
        <mesh geometry={geos.bar} material={winMats.frame} position={[0.78, (WINDOW.sill + WINDOW.top) / 2, 0.05]} />
        <mesh geometry={geos.lintel} material={winMats.frame} position={[0, WINDOW.top + 0.05, 0.06]} />
      </group>
    </>
  )
}
