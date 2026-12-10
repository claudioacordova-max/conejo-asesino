import { useFrame } from '@react-three/fiber'
import { useRef } from 'react'
import type { DirectionalLight, HemisphereLight } from 'three'
import { useGame } from '../game/store'
import Lamps from './Lamps'
import Level from './Level'

// The night: very low ambient, dark haze that swallows the far end of corridors and street, and the lamps.
// No shadows. Outside, a faint moonlight shows the street; it fades out once the player is inside, where only the
// lamps (a pool of real point lights) light the building. Its intensity changes, never its existence (no recompiles).
export const FOG_COLOR = '#08080a'
const MOON = 0.9
const AMBIENT = { street: 0.9, inside: 0.45 }

function Ambient() {
  const moon = useRef<DirectionalLight>(null)
  const sky = useRef<HemisphereLight>(null)
  useFrame((_, delta) => {
    const street = useGame.getState().phase === 'street'
    const k = Math.min(1, delta * 2)
    if (moon.current) moon.current.intensity += ((street ? MOON : 0) - moon.current.intensity) * k
    if (sky.current) sky.current.intensity += ((street ? AMBIENT.street : AMBIENT.inside) - sky.current.intensity) * k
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
