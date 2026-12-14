// Inline SVG icons (no network assets). They take the current text color.
export function KeyIcon() {
  return (
    <svg className="icon" viewBox="0 0 16 16" aria-hidden="true">
      <circle cx="5" cy="8" r="3" fill="none" stroke="currentColor" strokeWidth="1.5" />
      <path d="M8 8h6.5M12 8v2.5M14 8v2" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
    </svg>
  )
}

export function PauseIcon() {
  return (
    <svg className="icon" viewBox="0 0 16 16" aria-hidden="true">
      <rect x="3" y="2" width="3.5" height="12" rx="1" fill="currentColor" />
      <rect x="9.5" y="2" width="3.5" height="12" rx="1" fill="currentColor" />
    </svg>
  )
}

/** A speaker with sound waves, or crossed out when muted. */
export function SpeakerIcon({ muted }: { muted: boolean }) {
  return (
    <svg className="icon" viewBox="0 0 16 16" aria-hidden="true">
      <path d="M2 6h2.5L8 3v10L4.5 10H2Z" fill="currentColor" />
      {muted ? (
        <path d="M10.5 6l4 4M14.5 6l-4 4" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
      ) : (
        <path d="M10.5 5.5c1.2 1.4 1.2 3.6 0 5M12.5 3.5c2.3 2.5 2.3 6.5 0 9" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
      )}
    </svg>
  )
}

export function DoorIcon() {
  return (
    <svg className="icon" viewBox="0 0 16 16" aria-hidden="true">
      <path d="M3.5 14.5V2.5h9v12" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinejoin="round" />
      <path d="M1.5 14.5h13" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
      <circle cx="10" cy="8.5" r="1" fill="currentColor" />
    </svg>
  )
}

export function HideIcon() {
  return (
    <svg className="icon" viewBox="0 0 16 16" aria-hidden="true">
      <path d="M1.5 6.5c2 3 4 4 6.5 4s4.5-1 6.5-4" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
      <path d="M4 9.5 3 11.5M8 10.5v2.2M12 9.5l1 2" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
    </svg>
  )
}

export function ExitIcon() {
  return (
    <svg className="icon" viewBox="0 0 16 16" aria-hidden="true">
      <path d="M2 8h9M8 4.5 11.5 8 8 11.5" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M14 2.5v11" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
    </svg>
  )
}

/** A flashlight seen from the side, head to the right: with a beam when on, crossed out when off. */
export function FlashlightIcon({ on }: { on: boolean }) {
  return (
    <svg className="icon" viewBox="0 0 16 16" aria-hidden="true">
      <path d="M1 6.6h5.2l2.3-1.6v6L6.2 9.4H1Z" fill="currentColor" />
      <rect x="2.6" y="7.4" width="1.8" height="1.2" rx="0.3" fill="rgb(0 0 0 / 0.45)" />
      {on ? (
        <path d="M10 6.2 15 3.8M10 8h5.3M10 9.8l5 2.4" fill="none" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" />
      ) : (
        <path d="M2 2.5 14 13.5" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
      )}
    </svg>
  )
}

/** The knife: blade with a curved edge, crossguard and handle, pointing up-right. */
export function KnifeIcon() {
  return (
    <svg className="icon" viewBox="0 0 16 16" aria-hidden="true">
      <path d="M6.6 9.4 13.6 2.4c.4 2.6-1.4 5.6-5 8.4Z" fill="currentColor" />
      <path d="M4.6 8.6l2.8 2.8" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
      <path d="M5.9 10.1 2.4 13.6" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" />
    </svg>
  )
}
