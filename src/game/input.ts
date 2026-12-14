import type { KeyboardControlsEntry } from '@react-three/drei'
import { startStab } from './combat'
import { toggleHide } from './senses'
import { useGame } from './store'

// The target is mobile (touch joystick + look drag). The keys only help when testing on a desktop browser.
export enum Control {
  pause = 'pause',
  forward = 'forward',
  back = 'back',
  left = 'left',
  right = 'right',
  hide = 'hide',
  attack = 'attack',
}

// `up: false` = one-shot: drei fires onChange(true) once per physical press, not on key repeat.
export const keyMap: KeyboardControlsEntry<Control>[] = [
  { name: Control.pause, keys: ['Escape'], up: false },
  { name: Control.forward, keys: ['KeyW', 'ArrowUp'] },
  { name: Control.back, keys: ['KeyS', 'ArrowDown'] },
  { name: Control.left, keys: ['KeyA', 'ArrowLeft'] },
  { name: Control.right, keys: ['KeyD', 'ArrowRight'] },
  { name: Control.hide, keys: ['KeyE'], up: false },
  { name: Control.attack, keys: ['KeyF'], up: false },
]

export function onControlChange(name: string, pressed: boolean) {
  if (pressed && name === Control.pause) useGame.getState().togglePause()
  if (pressed && name === Control.hide && useGame.getState().screen === 'playing') toggleHide()
  if (pressed && name === Control.attack) startStab()
}
