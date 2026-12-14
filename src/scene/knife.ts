import { BoxGeometry, ExtrudeGeometry, Group, Mesh, MeshStandardMaterial, Shape } from 'three'

// Provisional knife built in code, shaped like the rabbit's (art-source/referencias/conejo-cuchillo.webp): a steel
// blade with a straight spine and a curved edge to the point, black crossguard and black handle. Origin at the grip
// centre, blade toward +Y, so it can hang from the guard's hand bone. Replaced by public/models/cuchillo.glb once
// the Blender model exists (same origin and axis).
const steel = new MeshStandardMaterial({ color: '#b9bec4', metalness: 0.85, roughness: 0.35 })
const black = new MeshStandardMaterial({ color: '#141414', roughness: 0.7 })

const bladeShape = new Shape()
bladeShape.moveTo(-0.019, 0)
bladeShape.lineTo(0.021, 0)
bladeShape.quadraticCurveTo(0.024, 0.13, 0, 0.22) // curved edge to the point
bladeShape.lineTo(-0.019, 0.15) // straight spine, clipped near the tip
bladeShape.lineTo(-0.019, 0)
const bladeGeometry = new ExtrudeGeometry(bladeShape, { depth: 0.006, bevelEnabled: false })
bladeGeometry.translate(0, 0, -0.003)

const guardGeometry = new BoxGeometry(0.085, 0.016, 0.022)
const handleGeometry = new BoxGeometry(0.026, 0.11, 0.022)

export function makeKnife(): Group {
  const knife = new Group()
  const blade = new Mesh(bladeGeometry, steel)
  blade.position.y = 0.063
  const crossguard = new Mesh(guardGeometry, black)
  crossguard.position.y = 0.055
  const handle = new Mesh(handleGeometry, black)
  knife.add(blade, crossguard, handle)
  return knife
}
