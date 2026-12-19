// Furniture that gives every room its identity, as pure data. The models come from Blender kits: three of furniture
// (art-source/kit_*/build_kit_*.py -> public/models/kit_*.glb) and three of decoration for the rooms where an ally
// can appear (art-source/tema_*/build_tema_*.py -> public/models/tema_*.glb). Each prop is one named root node in its
// kit, with its origin at the centre of its base (on the floor, also for the ones hung on a wall) and its front facing +Z.
//
// Placement is in grid cells (game/level.ts): a prop stands in cell (c, r), pushed against one of that cell's walls
// (its back to the wall, facing into the room) or, with no wall, centred in the cell. dx/dz shift it in metres.

export type Kit = 'kit_oficina' | 'kit_archivo' | 'kit_mantenimiento' | 'tema_archivo' | 'tema_oficina' | 'tema_mantenimiento'
/** The furniture kits, loaded first, and the decoration kits, loaded after them (scene/Furniture.tsx). */
export const BASE_KITS: Kit[] = ['kit_oficina', 'kit_archivo', 'kit_mantenimiento']
export const THEME_KITS: Kit[] = ['tema_archivo', 'tema_oficina', 'tema_mantenimiento']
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
  wall?: boolean // hung on a wall (no collision); `low` is the height of its lowest point, for the overlap checks
  low?: number
  sight?: boolean // a tall stack that blocks the line of sight (level.ts lineOfSight)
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
  // Archive, «paper maze».
  torre_cajas_a: { kit: 'tema_archivo', w: 0.9, d: 0.9, h: 2.1, nav: true, sight: true },
  torre_cajas_b: { kit: 'tema_archivo', w: 0.9, d: 0.8, h: 1.6, nav: true },
  pila_expedientes: { kit: 'tema_archivo', w: 0.8, d: 0.6, h: 0.8 },
  expedientes_suelo: { kit: 'tema_archivo', w: 1.4, d: 1.0, h: 0.06, collide: false },
  pared_pistas: { kit: 'tema_archivo', w: 2.2, d: 0.08, h: 2.2, collide: false, wall: true, low: 0.8 },
  caja_abierta: { kit: 'tema_archivo', w: 0.8, d: 0.7, h: 0.4 },
  // Open-plan office, «the day everyone left».
  mesa_cumple: { kit: 'tema_oficina', w: 1.6, d: 0.8, h: 1.0, nav: true },
  globos_desinflados: { kit: 'tema_oficina', w: 1.0, d: 0.8, h: 0.2, collide: false },
  globo_flojo: { kit: 'tema_oficina', w: 0.35, d: 0.35, h: 1.3, collide: false },
  guirnalda_caida: { kit: 'tema_oficina', w: 2.62, d: 0.08, h: 2.32, collide: false, wall: true, low: 0 },
  gorros_fiesta: { kit: 'tema_oficina', w: 0.6, d: 0.5, h: 0.21, collide: false },
  monitor_estatica: { kit: 'tema_oficina', w: 0.5, d: 0.46, h: 0.45, collide: false }, // its screen is animated
  // Maintenance, «makeshift shelter».
  colchon_mantas: { kit: 'tema_mantenimiento', w: 1.9, d: 0.9, h: 0.3 },
  latas_velas: { kit: 'tema_mantenimiento', w: 0.6, d: 0.5, h: 0.2, collide: false },
  mochila: { kit: 'tema_mantenimiento', w: 0.45, d: 0.35, h: 0.5 },
  herramientas_colgadas: { kit: 'tema_mantenimiento', w: 1.4, d: 0.12, h: 2.0, collide: false, wall: true, low: 1.1 },
  marcas_pared: { kit: 'tema_mantenimiento', w: 1.6, d: 0.03, h: 1.9, collide: false, wall: true, low: 0.9 },
  barricada: { kit: 'tema_mantenimiento', w: 1.3, d: 0.5, h: 1.5 },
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
  y?: number // m: standing on another prop (the monitor on a desk)
}

// Room by room. Cell ranges and doorways (kept clear) are in the comments.
export const PLACEMENTS: Placement[] = [
  // North corridor, far end of the building: the original key table.
  { n: 'mesa_auxiliar', c: 13, r: 1, wall: 'N', dx: 1, key: true },

  // A1, archive, «paper maze» (cols 4-11, rows 4-6; doors at (7,4) north, (4,5) west, (9,6) south). Stacks of boxes
  // stand out in the room with a way round each, so it is never seen whole: whoever searched here pinned the clues to
  // the north wall, behind the first stack, and left the files where they fell.
  { n: 'torre_cajas_a', c: 4, r: 4, wall: 'N', dx: -0.5, rot: 0.12 },
  { n: 'pila_expedientes', c: 5, r: 4, wall: 'N', dx: -0.55 },
  { n: 'pared_pistas', c: 5, r: 4, wall: 'N', dx: 1 },
  { n: 'expedientes_suelo', c: 6, r: 4, dx: -0.35, dz: -0.15, rot: 0.25 },
  { n: 'torre_cajas_b', c: 8, r: 4, wall: 'N', dx: 0.5, rot: -0.1 },
  { n: 'estanteria', c: 9, r: 4, wall: 'N' },
  { n: 'estanteria', c: 10, r: 4, wall: 'N' },
  { n: 'mueble_fichero', c: 11, r: 4, wall: 'E', item: true },
  { n: 'torre_cajas_a', c: 6, r: 5, rot: 0.3 },
  { n: 'armario', c: 4, r: 6, wall: 'W' },
  { n: 'torre_cajas_b', c: 5, r: 6, wall: 'S', dx: 0.45, rot: 0.15 },
  { n: 'estanteria', c: 6, r: 6, wall: 'S' },
  { n: 'estanteria_caida', c: 7, r: 6, wall: 'S' },
  { n: 'cajas_archivo', c: 8, r: 6, wall: 'S', item: true },
  { n: 'torre_cajas_a', c: 10, r: 6, wall: 'S', dx: 0.5 },
  { n: 'caja_abierta', c: 11, r: 6, wall: 'S', dx: -0.6 },
  { n: 'mesa_auxiliar', c: 8, r: 5, rot: 0.08, key: true },
  { n: 'papeles_suelo', c: 5, r: 5, rot: 0.6 },
  { n: 'expedientes_suelo', c: 9, r: 5, dx: 0.1, rot: -0.5 },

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

  // B2, open-plan office, «the day everyone left» (cols 16-23, rows 8-10; doors at (17,8) north, (23,9) east, (19,10)
  // south). A birthday in the middle of the room, left half eaten: chairs pushed back or knocked over, the bunting
  // coming off the north wall, balloons gone flat and one monitor still showing static.
  { n: 'escritorio', c: 18, r: 8, wall: 'N', key: true, keyX: -0.5 },
  { n: 'computador', c: 18, r: 8, wall: 'N', dx: 0.35, dz: 0.12 },
  { n: 'silla', c: 18, r: 8, dx: 0.8, dz: 0.5, rot: 0.3 },
  { n: 'escritorio', c: 21, r: 8, wall: 'N', item: true, keyX: 0.4 },
  { n: 'computador', c: 21, r: 8, wall: 'N', dx: -0.3, dz: 0.12 },
  { n: 'silla', c: 21, r: 9, dx: 0.4, rot: -1.9, tip: true },
  { n: 'escritorio', c: 21, r: 10, wall: 'S', item: true },
  { n: 'monitor_estatica', c: 21, r: 10, wall: 'S', dx: -0.45, y: 0.76 },
  { n: 'silla', c: 21, r: 10, dx: 0.65, dz: -0.55, rot: Math.PI - 0.2 },
  { n: 'archivador', c: 16, r: 8, wall: 'N', dx: -0.6 },
  { n: 'archivador', c: 16, r: 10, wall: 'W' },
  { n: 'archivador', c: 23, r: 8, wall: 'E', dz: -0.4, item: true },
  { n: 'planta_seca', c: 23, r: 10, wall: 'S', dx: 0.5 },
  { n: 'mesa_cumple', c: 20, r: 9, rot: 0.05 },
  { n: 'silla', c: 20, r: 9, dx: -0.3, dz: -0.78 }, // still at the table
  { n: 'silla', c: 20, r: 9, dx: 0.35, dz: 1.0, rot: 2.7, tip: true },
  { n: 'silla', c: 19, r: 9, dx: 0.3, dz: 0.2, rot: -1.2, tip: true },
  { n: 'guirnalda_caida', c: 19, r: 8, wall: 'N', dx: 1 },
  { n: 'globos_desinflados', c: 20, r: 8, dx: 0.2, dz: 0.15, rot: 0.4 },
  { n: 'globos_desinflados', c: 22, r: 10, dx: -0.1, dz: -0.2, rot: 2.3 },
  { n: 'globo_flojo', c: 21, r: 9, dx: -0.55, dz: -0.45 },
  { n: 'gorros_fiesta', c: 20, r: 10, dx: 0.1, dz: -0.1, rot: -0.6 },

  // Maintenance, «makeshift shelter» (cols 1-8, rows 15-17; door at (4,15)). Someone lived here for weeks: a bed in the
  // south-west corner with the days scratched on the wall above it, empty tins and dead candles, a backpack, the tools
  // hung within reach of the bed and, beside the only door, the planks they wedged against it at night. (The old
  // pegboard is gone: the tools now hang by the bed.)
  { n: 'estante_limpieza', c: 1, r: 15, wall: 'N' },
  { n: 'estante_limpieza', c: 2, r: 15, wall: 'N', dx: 0.1 },
  { n: 'barricada', c: 5, r: 15, wall: 'N', dx: 0.4, rot: 0.06 },
  { n: 'banco_trabajo', c: 7, r: 15, wall: 'N', dx: -0.1, key: true, keyX: 0.45 },
  { n: 'armario', c: 8, r: 17, wall: 'E' },
  { n: 'carro_limpieza', c: 3, r: 17, wall: 'S', item: true },
  { n: 'colchon_mantas', c: 1, r: 17, wall: 'S', rot: Math.PI }, // pillow in the corner
  { n: 'marcas_pared', c: 1, r: 17, wall: 'S', dx: 0.05 },
  { n: 'mochila', c: 2, r: 17, wall: 'S', dx: -0.7, rot: -0.35 },
  { n: 'latas_velas', c: 2, r: 17, wall: 'S', dx: 0.05, dz: -0.05, rot: 0.3 },
  { n: 'bidones', c: 1, r: 16, wall: 'W', item: true },
  { n: 'herramientas_colgadas', c: 1, r: 16, wall: 'W' },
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
