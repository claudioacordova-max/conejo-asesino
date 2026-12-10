import { useRef, useState, type PointerEvent } from 'react'
import { addLook, moveInput } from '../game/controls'

// Two touch zones under the HUD: left half = floating joystick (appears where the thumb lands),
// right half = drag to orbit the camera. Sizes are in stage design pixels (the stage is 390 tall).
const JOY_RADIUS = 52

type Stick = { id: number; ox: number; oy: number; kx: number; ky: number }

// Keep receiving moves when the finger leaves the zone. Can throw for a pointer that is already gone.
function capture(e: PointerEvent<HTMLDivElement>) {
  try {
    e.currentTarget.setPointerCapture(e.pointerId)
  } catch {
    // ignore
  }
}

function designScale(el: HTMLElement) {
  return el.getBoundingClientRect().height / 390
}

export default function TouchControls() {
  const [stick, setStick] = useState<Stick | null>(null)
  const lookPointer = useRef<{ id: number; x: number; y: number } | null>(null)

  const onJoyDown = (e: PointerEvent<HTMLDivElement>) => {
    if (stick) return
    capture(e)
    const rect = e.currentTarget.getBoundingClientRect()
    const k = designScale(e.currentTarget)
    const ox = (e.clientX - rect.left) / k
    const oy = (e.clientY - rect.top) / k
    setStick({ id: e.pointerId, ox, oy, kx: 0, ky: 0 })
  }
  const onJoyMove = (e: PointerEvent<HTMLDivElement>) => {
    if (!stick || e.pointerId !== stick.id) return
    const rect = e.currentTarget.getBoundingClientRect()
    const k = designScale(e.currentTarget)
    let dx = (e.clientX - rect.left) / k - stick.ox
    let dy = (e.clientY - rect.top) / k - stick.oy
    const len = Math.hypot(dx, dy)
    if (len > JOY_RADIUS) {
      dx = (dx / len) * JOY_RADIUS
      dy = (dy / len) * JOY_RADIUS
    }
    moveInput.x = dx / JOY_RADIUS
    moveInput.y = -dy / JOY_RADIUS
    setStick({ ...stick, kx: dx, ky: dy })
  }
  const onJoyUp = (e: PointerEvent<HTMLDivElement>) => {
    if (!stick || e.pointerId !== stick.id) return
    moveInput.x = 0
    moveInput.y = 0
    setStick(null)
  }

  const onLookDown = (e: PointerEvent<HTMLDivElement>) => {
    if (lookPointer.current) return
    capture(e)
    lookPointer.current = { id: e.pointerId, x: e.clientX, y: e.clientY }
  }
  const onLookMove = (e: PointerEvent<HTMLDivElement>) => {
    const p = lookPointer.current
    if (!p || e.pointerId !== p.id) return
    const k = designScale(e.currentTarget)
    addLook((e.clientX - p.x) / k, (e.clientY - p.y) / k)
    p.x = e.clientX
    p.y = e.clientY
  }
  const onLookUp = (e: PointerEvent<HTMLDivElement>) => {
    if (lookPointer.current?.id === e.pointerId) lookPointer.current = null
  }

  return (
    <div className="touch-controls">
      <div
        className="touch-zone touch-zone-move"
        onPointerDown={onJoyDown}
        onPointerMove={onJoyMove}
        onPointerUp={onJoyUp}
        onPointerCancel={onJoyUp}
      >
        {stick ? (
          <div className="joystick" style={{ left: `calc(${stick.ox} * var(--ui-px))`, top: `calc(${stick.oy} * var(--ui-px))` }}>
            <div
              className="joystick-knob"
              style={{ transform: `translate(calc(${stick.kx} * var(--ui-px)), calc(${stick.ky} * var(--ui-px)))` }}
            />
          </div>
        ) : (
          <div className="joystick joystick-idle" aria-hidden="true">
            <div className="joystick-knob" />
          </div>
        )}
      </div>
      <div
        className="touch-zone touch-zone-look"
        onPointerDown={onLookDown}
        onPointerMove={onLookMove}
        onPointerUp={onLookUp}
        onPointerCancel={onLookUp}
      />
    </div>
  )
}
