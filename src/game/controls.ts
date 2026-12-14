// Continuous movement input shared by the touch joystick, the look drag and the keyboard (desktop debugging).
// Mutable module state read every frame by the scene: no React rerenders.
export const moveInput = { x: 0, y: 0 } // joystick, -1..1; y > 0 = forward
export const look = { yaw: 0, pitch: 0.24 } // camera orbit around the player (radians)
/**
 * Where the flashlight beam points (world radians; yaw around Y with 0 = +z, pitch > 0 up), smoothed, and its yaw
 * relative to the body. scene/Player.tsx writes it every frame; the developer mode shows it.
 */
export const beam = { yaw: 0, pitch: 0, rel: 0, atLimit: false }

export const LOOK_SPEED = 0.006 // radians per design pixel dragged
export const PITCH_MIN = 0.08
export const PITCH_MAX = 0.9

export function addLook(dx: number, dy: number) {
  look.yaw -= dx * LOOK_SPEED
  look.pitch = Math.min(PITCH_MAX, Math.max(PITCH_MIN, look.pitch + dy * LOOK_SPEED))
}

export function resetControls() {
  moveInput.x = 0
  moveInput.y = 0
  look.yaw = 0
  look.pitch = 0.24
}
