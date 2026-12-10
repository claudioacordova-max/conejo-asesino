import { useFrame } from '@react-three/fiber'
import { useGame } from '../game/store'

// Advances the survival timer once per frame while playing.
export default function GameClock() {
  const tick = useGame((s) => s.tick)
  useFrame((_, delta) => tick(delta))
  return null
}
