import type { KeyboardControlsEntry } from '@react-three/drei'
import { useGame } from './store'

// The target is mobile (touch joystick + look drag). The keys only help when testing on a desktop browser.
export enum Control {
  pause = 'pause',
  forward = 'forward',
  back = 'back',
  left = 'left',
  right = 'right',
}

// `up: false` = one-shot: drei fires onChange(true) once per physical press, not on key repeat.
export const keyMap: KeyboardControlsEntry<Control>[] = [
  { name: Control.pause, keys: ['Escape'], up: false },
  { name: Control.forward, keys: ['KeyW', 'ArrowUp'] },
  { name: Control.back, keys: ['KeyS', 'ArrowDown'] },
  { name: Control.left, keys: ['KeyA', 'ArrowLeft'] },
  { name: Control.right, keys: ['KeyD', 'ArrowRight'] },
]

export function onControlChange(name: string, pressed: boolean) {
  if (pressed && name === Control.pause) useGame.getState().togglePause()
}
