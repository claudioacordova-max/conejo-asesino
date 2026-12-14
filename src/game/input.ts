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
  run = 'run',
  sneak = 'sneak',
  flashlight = 'flashlight',
}

// `up: false` = one-shot: drei fires onChange(true) once per physical press, not on key repeat.
// Paces: WASD walks, holding Shift runs, holding C sneaks. Not Ctrl: Ctrl+W closes the tab and Ctrl+S/D/A are
// browser shortcuts that cannot all be blocked.
export const keyMap: KeyboardControlsEntry<Control>[] = [
  { name: Control.pause, keys: ['Escape'], up: false },
  { name: Control.forward, keys: ['KeyW', 'ArrowUp'] },
  { name: Control.back, keys: ['KeyS', 'ArrowDown'] },
  { name: Control.left, keys: ['KeyA', 'ArrowLeft'] },
  { name: Control.right, keys: ['KeyD', 'ArrowRight'] },
  { name: Control.hide, keys: ['KeyE'], up: false },
  { name: Control.attack, keys: ['KeyF'], up: false },
  { name: Control.run, keys: ['ShiftLeft', 'ShiftRight'] },
  { name: Control.sneak, keys: ['KeyC'] },
  { name: Control.flashlight, keys: ['KeyL'], up: false },
]

export function onControlChange(name: string, pressed: boolean) {
  if (pressed && name === Control.pause) useGame.getState().togglePause()
  if (pressed && name === Control.hide && useGame.getState().screen === 'playing') toggleHide()
  if (pressed && name === Control.attack) startStab()
  if (pressed && name === Control.flashlight) useGame.getState().toggleFlashlight()
}
