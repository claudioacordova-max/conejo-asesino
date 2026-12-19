import { useFrame, useThree } from '@react-three/fiber'
import { useRef } from 'react'
import type { DirectionalLight, Fog, HemisphereLight } from 'three'
import { endingFx } from '../game/ending'
import { useGame } from '../game/store'
import Lamps from './Lamps'
import Level from './Level'

// The night: very low ambient, dark haze that swallows the far end of corridors and street, and the lamps.
// No shadows. Outside, a faint moonlight shows the street; it fades out once the player is inside, where only the
// lamps (a pool of real point lights) light the building. Its intensity changes, never its existence (no recompiles).
export const FOG_COLOR = '#08080a'
const MOON = 0.9
const AMBIENT = { street: 0.9, inside: 0.45 }
// The haze starts further out with the flashlight on, so the beam reaches down a corridor; off, it closes in.
const FOG_NEAR = { on: 7, off: 3 }
const FOG_FAR = { on: 30, off: 26 }

function Ambient() {
  const moon = useRef<DirectionalLight>(null)
  const sky = useRef<HemisphereLight>(null)
  const scene = useThree((s) => s.scene)
  useFrame((_, delta) => {
    const state = useGame.getState()
    // The endings (game/ending.ts endingFx): street light for the victory, a readable room from above after a defeat.
    const street = state.phase === 'street' || endingFx.street
    const k = Math.min(1, delta * 2)
    // Changing fog numbers needs no shader recompile.
    const fog = scene.fog as Fog | null
    if (fog) {
      const on = state.flashlightOn && state.battery > 0
      const want = endingFx.fog ?? { near: on ? FOG_NEAR.on : FOG_NEAR.off, far: on ? FOG_FAR.on : FOG_FAR.off }
      fog.near += (want.near - fog.near) * Math.min(1, delta * 3)
      fog.far += (want.far - fog.far) * Math.min(1, delta * 3)
    }
    if (moon.current) moon.current.intensity += ((street ? MOON : 0) - moon.current.intensity) * k
    const skyWant = endingFx.sky ?? (street ? AMBIENT.street : AMBIENT.inside)
    if (sky.current) sky.current.intensity += (skyWant - sky.current.intensity) * k
  })
  return (
    <>
      <hemisphereLight ref={sky} args={['#46506a', '#15110d', AMBIENT.street]} />
      <directionalLight ref={moon} position={[-12, 25, 30]} color="#8ea2d6" intensity={MOON} />
    </>
  )
}

export default function World() {
  return (
    <>
      <color attach="background" args={[FOG_COLOR]} />
      <fog attach="fog" args={[FOG_COLOR, 3, 26]} />
      <Ambient />
      <Level />
      <Lamps />
    </>
  )
}
