// Furniture that gives every room its identity, as pure data. The models come from three Blender kits
// (art-source/kit_*/build_kit_*.py -> public/models/kit_*.glb); each prop is one named root node in its kit, with its
// origin at the centre of its base and its front facing +Z.
//
// Placement is in grid cells (game/level.ts): a prop stands in cell (c, r), pushed against one of that cell's walls
// (its back to the wall, facing into the room) or, with no wall, centred in the cell. dx/dz shift it in metres.

export type Kit = 'kit_oficina' | 'kit_archivo' | 'kit_mantenimiento'
export type HideKind = 'escritorio' | 'armario'

type PropDef = {
  kit: Kit
  w: number // m, along the prop's own X (its width, seen from the front)
  d: number // m, along its own Z (depth, front to back)
  h: number // m
  nav?: boolean // creatures avoid its cell (big props); small ones they walk past
  collide?: boolean // the player bumps into it (default true)
  hide?: HideKind // a hiding place
  top?: number // m: height of a free surface where the key can lie
}

// Footprints are the ones asked of the modellers (the briefs), so collisions match the models.
export const PROPS = {
  escritorio: { kit: 'kit_oficina', w: 1.6, d: 0.8, h: 0.76, nav: true, hide: 'escritorio', top: 0.76 },
  silla: { kit: 'kit_oficina', w: 0.6, d: 0.6, h: 0.95 },
  computador: { kit: 'kit_oficina', w: 0.5, d: 0.45, h: 0.45, collide: false },
  archivador: { kit: 'kit_oficina', w: 0.5, d: 0.65, h: 1.35, nav: true },
  mesa_reuniones: { kit: 'kit_oficina', w: 2.4, d: 1.1, h: 0.76, nav: true, top: 0.76 },
  mesa_auxiliar: { kit: 'kit_oficina', w: 1.2, d: 0.7, h: 0.82, nav: true, top: 0.82 },
  pizarra: { kit: 'kit_oficina', w: 1.5, d: 0.55, h: 1.8 },
  planta_seca: { kit: 'kit_oficina', w: 0.4, d: 0.4, h: 1.1 },
  armario: { kit: 'kit_archivo', w: 1.0, d: 0.6, h: 2.0, nav: true, hide: 'armario' },
  estanteria: { kit: 'kit_archivo', w: 2.0, d: 0.45, h: 2.2, nav: true },
  estanteria_caida: { kit: 'kit_archivo', w: 2.0, d: 0.45, h: 2.2, nav: true },
  cajas_archivo: { kit: 'kit_archivo', w: 0.8, d: 0.45, h: 0.7 },
  papeles_suelo: { kit: 'kit_archivo', w: 1.2, d: 0.8, h: 0.12, collide: false },
  mueble_fichero: { kit: 'kit_archivo', w: 0.9, d: 0.5, h: 1.1, nav: true },
  carro_limpieza: { kit: 'kit_mantenimiento', w: 1.0, d: 0.55, h: 1.05, nav: true },
  balde_trapeador: { kit: 'kit_mantenimiento', w: 0.5, d: 0.4, h: 1.3 },
  estante_limpieza: { kit: 'kit_mantenimiento', w: 1.4, d: 0.45, h: 1.8, nav: true },
  escoba: { kit: 'kit_mantenimiento', w: 0.35, d: 0.2, h: 1.4, collide: false },
  bidones: { kit: 'kit_mantenimiento', w: 0.6, d: 0.35, h: 0.5 },
  banco_trabajo: { kit: 'kit_mantenimiento', w: 1.6, d: 0.7, h: 0.9, nav: true, top: 0.9 },
  letrero_mojado: { kit: 'kit_mantenimiento', w: 0.32, d: 0.3, h: 0.62 },
  tablero_herramientas: { kit: 'kit_mantenimiento', w: 1.2, d: 0.1, h: 1.9 },
} satisfies Record<string, PropDef>

export type PropName = keyof typeof PROPS
export const propDef = (n: PropName): PropDef => PROPS[n]

export type Wall = 'N' | 'S' | 'E' | 'W'
export type Placement = {
  n: PropName
  c: number
  r: number
  wall?: Wall
  dx?: number
  dz?: number
  rot?: number // extra yaw (radians) on top of the wall's
  tip?: boolean // knocked over (chairs): lies on its back, no collision
  key?: boolean // one of the places where the key (and the knife) can appear; batteries too
  item?: boolean // a place only for smaller finds (batteries): drawers, shelves, crates (stage 14)
  keyX?: number // m, where on the surface the find lies, along the prop's width (default centre)
}

// Room by room. Cell ranges and doorways (kept clear) are in the comments.
export const PLACEMENTS: Placement[] = [
  // North corridor, far end of the building: the original key table.
  { n: 'mesa_auxiliar', c: 13, r: 1, wall: 'N', dx: 1, key: true },

  // A1, archive (cols 4-11, rows 4-6; doors at (7,4) north, (4,5) west, (9,6) south).
  { n: 'estanteria', c: 5, r: 4, wall: 'N' },
  { n: 'estanteria_caida', c: 6, r: 4, wall: 'N' },
  { n: 'estanteria', c: 9, r: 4, wall: 'N' },
  { n: 'estanteria', c: 10, r: 4, wall: 'N' },
  { n: 'mueble_fichero', c: 11, r: 4, wall: 'E', item: true },
  { n: 'armario', c: 4, r: 6, wall: 'W' },
  { n: 'estanteria', c: 6, r: 6, wall: 'S' },
  { n: 'estanteria_caida', c: 7, r: 6, wall: 'S' },
  { n: 'cajas_archivo', c: 8, r: 6, wall: 'S', item: true },
  { n: 'estanteria', c: 10, r: 6, wall: 'S' },
  { n: 'cajas_archivo', c: 11, r: 6, wall: 'S' },
  { n: 'mesa_auxiliar', c: 8, r: 5, rot: 0.08, key: true },
  { n: 'papeles_suelo', c: 5, r: 5, rot: 0.6 },
  { n: 'papeles_suelo', c: 10, r: 5, rot: -0.4 },

  // A2, empty room where the rabbit waits (cols 4-11, rows 8-10): only boxes, a fallen chair, a dead plant and a
  // crate of files by the north wall, clear of the door at (9,7).
  { n: 'silla', c: 9, r: 10, rot: 2.2, tip: true },
  { n: 'planta_seca', c: 11, r: 8, wall: 'N', dx: 0.5 },
  { n: 'cajas_archivo', c: 6, r: 8, wall: 'N', item: true },

  // B1, meeting room where the cat waits (cols 16-23, rows 4-6; doors at (20,4) north, (23,5) east, (17,6) south).
  { n: 'mesa_reuniones', c: 19, r: 5, dx: 1, key: true, keyX: -0.6 },
  { n: 'silla', c: 19, r: 5, dx: 0.4, dz: -0.85, rot: Math.PI + 0.2 },
  { n: 'silla', c: 20, r: 5, dx: 0.6, dz: -0.9, rot: Math.PI - 0.5 },
  { n: 'silla', c: 19, r: 5, dx: 0.5, dz: 0.9, rot: 0.1 },
  { n: 'silla', c: 18, r: 5, dx: 0.2, rot: 1.2, tip: true },
  { n: 'pizarra', c: 16, r: 5, wall: 'W' },
  { n: 'planta_seca', c: 16, r: 4, wall: 'N', dx: -0.5 },
  { n: 'armario', c: 23, r: 4, wall: 'E' },
  { n: 'planta_seca', c: 22, r: 6, wall: 'S', dx: 0.3 },

  // B2, open-plan office (cols 16-23, rows 8-10; doors at (17,8) north, (23,9) east, (19,10) south).
  { n: 'escritorio', c: 18, r: 8, wall: 'N', key: true, keyX: -0.5 },
  { n: 'computador', c: 18, r: 8, wall: 'N', dx: 0.35, dz: 0.12 },
  { n: 'silla', c: 18, r: 8, dx: 0.8, dz: 0.5, rot: 0.3 },
  { n: 'escritorio', c: 21, r: 8, wall: 'N', item: true, keyX: 0.4 },
  { n: 'computador', c: 21, r: 8, wall: 'N', dx: -0.3, dz: 0.12 },
  { n: 'silla', c: 21, r: 9, dx: 0.4, rot: -1.9, tip: true },
  { n: 'escritorio', c: 21, r: 10, wall: 'S', item: true },
  { n: 'silla', c: 21, r: 10, dx: 0.65, dz: -0.55, rot: Math.PI - 0.2 },
  { n: 'archivador', c: 16, r: 8, wall: 'N', dx: -0.6 },
  { n: 'archivador', c: 16, r: 10, wall: 'W' },
  { n: 'archivador', c: 23, r: 8, wall: 'E', dz: -0.4, item: true },
  { n: 'planta_seca', c: 23, r: 10, wall: 'S', dx: 0.5 },

  // Storage, now the maintenance room (cols 1-8, rows 15-17; door at (4,15)).
  { n: 'estante_limpieza', c: 1, r: 15, wall: 'N' },
  { n: 'estante_limpieza', c: 2, r: 15, wall: 'N', dx: 0.1 },
  { n: 'tablero_herramientas', c: 6, r: 15, wall: 'N' },
  { n: 'banco_trabajo', c: 7, r: 15, wall: 'N', dx: -0.1, key: true, keyX: 0.45 },
  { n: 'armario', c: 8, r: 17, wall: 'E' },
  { n: 'carro_limpieza', c: 3, r: 17, wall: 'S', item: true },
  { n: 'balde_trapeador', c: 2, r: 17, wall: 'S', dx: -0.2 },
  { n: 'bidones', c: 1, r: 16, wall: 'W', item: true },
  { n: 'escoba', c: 8, r: 16, wall: 'E', dz: -0.4 },
  { n: 'letrero_mojado', c: 5, r: 16, rot: 0.5 },

  // Office by the reception, where the bear waits (cols 19-26, rows 15-17; door at (23,15)).
  { n: 'escritorio', c: 21, r: 15, wall: 'N', dx: 0.3, key: true, keyX: 0.25 },
  { n: 'computador', c: 21, r: 15, wall: 'N', dx: -0.05, dz: 0.12 },
  { n: 'silla', c: 21, r: 15, dx: 1.05, dz: 0.55, rot: 0.4 },
  { n: 'archivador', c: 19, r: 15, wall: 'N', dx: -0.5 },
  { n: 'archivador', c: 19, r: 16, wall: 'W', item: true },
  { n: 'armario', c: 26, r: 15, wall: 'E' },
  { n: 'cajas_archivo', c: 19, r: 17, wall: 'S', item: true },
  { n: 'papeles_suelo', c: 22, r: 17, rot: 0.3 },
  { n: 'silla', c: 24, r: 17, rot: -0.7, tip: true },
  { n: 'planta_seca', c: 26, r: 17, wall: 'S', dx: 0.5 },

  // Long side corridors along the building's outer walls (cols 1-2 west, 25-26 east): one wardrobe each, halfway.
  { n: 'armario', c: 1, r: 8, wall: 'W' },
  { n: 'armario', c: 26, r: 8, wall: 'E' },

  // Reception and corridors: a few touches.
  { n: 'planta_seca', c: 10, r: 15, wall: 'N', dx: -0.4 },
  { n: 'letrero_mojado', c: 8, r: 13, dz: 0.4, rot: 0.3 },
]
