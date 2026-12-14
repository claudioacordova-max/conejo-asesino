import { useFrame } from '@react-three/fiber'
import { Vector3 } from 'three'
import { setListener } from './engine'

const forward = new Vector3()

/** Keeps the Web Audio listener on the camera, so creature sounds pan with what is on screen. */
export default function SoundListener() {
  useFrame(({ camera }) => {
    camera.getWorldDirection(forward)
    setListener(camera.position.x, camera.position.y, camera.position.z, forward.x, forward.y, forward.z)
  })
  return null
}
