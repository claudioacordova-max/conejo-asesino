# Conejo Asesino (título de trabajo)

Documento vivo del juego en modo ágil. Las secciones **del diseñador** solo cambian cuando el diseñador lo pide o lo aprueba; el agente nunca altera en silencio sus reglas ni sus números. Las secciones **del agente** las mantiene el agente al día.

## Idea

<!-- Del diseñador. 1–3 líneas: qué es el juego y qué debe sentir quien juega. -->

Juego de terror en tercera persona para celular. Eres un guardia de seguridad que llega a cuidar un edificio; dentro, distintas criaturas te persiguen y tienes que escapar.

## Reglas

<!-- Del diseñador. Reglas del juego, una por línea. -->

- Vista en tercera persona.
- Las criaturas persiguen al guardia; si una lo alcanza, pierde.
- La llave aparece encima de una mesa o escritorio elegido al azar entre varios lugares del edificio, distinto en cada partida; con la llave puede salir por la puerta principal y gana.
- El guardia puede esconderse debajo de un escritorio o dentro de un armario (primera versión, simple): las criaturas saben siempre dónde está salvo cuando está escondido. Si una criatura lo ve entrar, lo saca y pierde. Si no, lo pierden: lo buscan cerca del escondite y después rondan por el edificio. Al salir vuelven a perseguirlo (de inmediato las que lo ven salir).
- El oso revisa los armarios que tiene cerca y el gato los escritorios; el conejo no revisa escondites.
- El conejo, y solo él, lleva siempre un cuchillo en la mano desde el principio (referencia `art-source/referencias/conejo-cuchillo.webp`: hoja metálica en punta, guarda y mango negros; no hace falta que brille tanto, pero debe leerse como metal).
- En el edificio se pueden encontrar objetos útiles además de la llave: por ahora el cuchillo, en otra de las mesas de la llave elegida al azar. Las pilas para la linterna quedan para cuando se diseñe la linterna.
- Combate con cuchillo: con el cuchillo aparece un botón de ataque. La estocada del guardia es más rápida que el ataque de las criaturas: si aciertas antes de que te golpeen, la criatura cae al suelo herida y se queda ahí hasta recuperarse; si no eres lo bastante rápido, te atrapa y pierdes. Si fallas la estocada, hay que esperar antes de la siguiente. Por ahora el cuchillo no se rompe (prueba; se evaluará después).
- Cada sala tiene identidad propia: archivo, mantenimiento, oficinas abandonadas, sala de reuniones y alguna sala vacía.
- Sin contador de tiempo en pantalla.
- El protagonista es un guardia de seguridad.
- La partida comienza en la calle; el jugador entra al edificio que debe cuidar y ahí empieza el juego.
- Todo el juego ocurre dentro del edificio (ya no en un bosque).
- Te persiguen distintas criaturas: el conejo asesino (referencia en `art-source/referencias/conejo.webp`: cabeza y cuerpo de papel o cartón arrugado, orejas largas y rectas, ojos rectangulares, boca en zigzag, cuello, brazos y piernas como cajas), un gato (`art-source/referencias/gato.webp`) y un oso (`art-source/referencias/oso.webp`), del mismo estilo de cartón.

## Números

<!-- Del diseñador. Valores de balance (vidas, tiempos, costes, velocidades...). -->

Sin definir. Valores provisionales del agente (en `src/scene/Player.tsx` y `src/scene/Creature.tsx`):

- Guardia: hasta 4 m/s según el empuje del joystick.
- Conejo: despierta a los 3 s de entrar, 3,2 m/s. Gato: a los 15 s, 3,5 m/s. Oso: a los 30 s, 2,6 m/s.
- Te alcanzan a 0,85 m. La llave se recoge a 1,3 m; puede estar en 6 lugares (`src/game/rooms.ts`, marcados `key`).
- Esconderse (`src/game/senses.ts`): botón a 1,1 m del escondite; una criatura te ve a menos de 10 m sin pared de por medio; buscan 8 s cerca del escondite; 3 s de gracia al salir; el oso y el gato revisan su escondite si pasan a menos de 3 m. Al buscar y rondar caminan a 1,5 m/s.

- Cuchillo (del diseñador): la criatura apuñalada queda en el suelo 10 s; tras una estocada fallida, 5 s de espera. Usos ilimitados por ahora.
- Cuchillo (provisionales del agente, `src/game/combat.ts`): estocada de 0,35 s que acierta a los 0,15 s, alcance 1,9 m en un arco de unos 70° por delante, y gira sola hacia la criatura más cercana a menos de 2,6 m. La criatura se detiene a 1,3 m para atacar y su golpe llega 0,5 s después (alcance 1,7 m). El cuchillo se recoge a 1,3 m.

## Preguntas abiertas

<!-- Del diseñador. Lo que aún no está decidido; el agente puede añadir preguntas, pero no las responde por su cuenta. -->

- ¿Velocidades del guardia y de cada criatura, y cuándo despierta cada una? ¿Hay carrera o resistencia?
- ¿Las criaturas saben siempre dónde está el guardia (así es ahora) o deben verlo u oírlo?
- ¿Cómo es el edificio por dentro (oficinas, hospital, bodega...)? Se parte de pasillos deteriorados como en la referencia del conejo.
- ¿Orientación? Se eligió horizontal (`mobile-landscape`), lo habitual en tercera persona con joystick; se puede cambiar a vertical.

## Plan actual

<!-- Del agente. Lista corta y ordenada de bloques jugables del encargo en curso; se marca cada bloque al publicarlo. -->

1. [x] Escena base: personaje provisional, joystick táctil, cámara en tercera persona orbitable.
2. [x] Entorno: calle con la entrada del edificio y su interior (pasillos y habitaciones); al entrar empieza la partida.
3. [x] Modelo del conejo en Blender (prueba del flujo Blender ágil), integrado en la escena sin persecución todavía.
4. [x] Modelo del guardia en Blender con linterna, integrado como protagonista.
5. [x] Modelos del gato y del oso en Blender (Gemini Neon por Antigravity).
6. [x] Persecución, llave al fondo, salida para ganar y derrota al ser alcanzado; sin contador de tiempo.
7. [x] Llave en un lugar al azar entre 6 mesas y escritorios.
8. [x] Esconderse bajo escritorios y en armarios; criaturas que buscan y rondan; el oso revisa armarios y el gato escritorios.
9. [x] Identidad de las salas con tres kits de muebles en Blender (Gemini por Antigravity): oficina, archivo y mantenimiento.
10. [x] Cuchillo en la mano del conejo (Blender), cuchillo encontrable para el guardia, botón de ataque, estocada y aturdido de las tres criaturas.

Pendientes para después (pedidos por el diseñador el 2026-12-14, sin empezar):

- Linterna: que el guardia la sostenga firme y alumbre hacia donde mira (hoy el brazo la bambolea), y pilas que se gastan.
- Detección: líneas de visión y ruido que se entiendan (cuándo haces ruido y cuándo no).
- Escondites: que las criaturas salgan de la sala después de un momento y dejen una ventana clara para escapar.
- Oscuridad: definir si las zonas oscuras sirven para esconderse.

## Estado

<!-- Del agente. Breve: qué se puede jugar ahora y problemas conocidos. -->

- Jugable: título → calle de noche frente al «Edificio Miraflores» → al entrar, la puerta se cierra y el objetivo pasa a «Busca la llave». La llave brilla sobre una de 6 mesas o escritorios, elegida al azar en cada partida (pasillo norte, archivo, sala de reuniones, oficina abierta, mantenimiento y oficina del jefe). Con la llave, la puerta se reabre («Sal por la puerta principal») y salir a la calle da «Escapaste». Si una criatura te alcanza, ataca, el guardia se cubre y aparece «Te atraparon». Interior: recibidor, mantenimiento (antes bodega), oficina del jefe, archivo (A1), sala vacía con cajas (A2, conejo), sala de reuniones (B1, gato), oficina abierta (B2) y pasillos en bucle (`src/game/level.ts`; muebles en `src/game/rooms.ts`).
- Esconderse: junto a un escritorio (4: tres en la oficina abierta y uno en la del jefe) o un armario (6: archivo, sala de reuniones, mantenimiento, oficina del jefe y uno a media altura de cada pasillo lateral largo, oeste y este) aparece el botón redondo «Esconderse» abajo a la derecha (tecla E en escritorio); en rojo con «Te están viendo» si una criatura despierta te ve. Bajo el escritorio la vista queda baja; en el armario, entre rejillas; se puede girar un poco la vista. Las puertas del armario se abren al entrar, al salir y cuando te sacan.
- Criaturas (`src/scene/Creature.tsx`): cazar → si te ven entrar, ir a sacarte; si no, buscar 8 s cerca del escondite y rondar caminando; vuelven a cazar al salir (3 s de gracia). El oso revisa armarios y el gato escritorios a menos de 3 m.
- Muebles: tres kits de Blender hechos en paralelo por Gemini (`art-source/kit_oficina`, `kit_archivo`, `kit_mantenimiento` → `public/models/kit_*.glb`; 2.602, 2.920 y 2.880 triángulos; 271, 327 y 386 KB; un material y una textura por kit). Cada kit se fusiona en una sola malla al cargar (3 llamadas de dibujo más las puertas de los armarios). Joystick a la izquierda, cámara arrastrando a la derecha; WASD en escritorio.
- Conejo: modelo de Blender (`art-source/conejo/build_conejo.py` → `public/models/conejo.glb`, 972 triángulos, 344 KB, animaciones `idle`, `walk`, `run`, `attack`, `stun`; con el cuchillo: 1.044 triángulos, 375 KB). - Gato (2,3 m, 1.012 triángulos, 364 KB) y oso (2,4 m, 1.048 triángulos, 377 KB): mismo esqueleto y animaciones que el conejo (`idle`, `walk`, `run`, `attack`, `stun`); Componente común `src/scene/Creature.tsx`.
- Persecución: cada criatura espera en su habitación (conejo en A2, gato en B1, oso en la oficina) y luego te busca siempre por el camino más corto de la cuadrícula (`src/game/chase.ts`), corriendo con su animación `run`.
- Guardia: modelo de Blender (`art-source/guardia/build_guardia.py` → `public/models/guardia.glb`, 2.230 triángulos, 411 KB, animaciones `idle`, `walk`, `run`, `caught`, `stab`; hueso `cuchillo_mano`). Pasa de `idle` a `walk` o `run` según cuánto se empuja el joystick (la velocidad ahora es proporcional al empuje, hasta 4 m/s). Su linterna lleva una luz real. `caught` se reproduce al ser alcanzado.
- Decisiones provisionales del agente: letrero «Edificio Miraflores», puerta que se cierra sola, 5 lámparas apagadas y 2 que parpadean, luz tenue sobre el guardia.
- Rendimiento en escritorio con GPU Intel (antes de los muebles): 20–26 llamadas de dibujo, unos 7.700 triángulos, 5 luces puntuales. Los muebles suman unos 25.000 triángulos y unas 11 llamadas de dibujo; falta medirlo en un teléfono (`?fps`).
- Cuchillo: el conejo lo lleva siempre en la mano derecha (en alto en `idle`, puñalada en `attack`). El guardia puede encontrar otro sobre una de las 6 mesas (nunca la de la llave): brilla y gira; al recogerlo aparece en su mano izquierda, un icono arriba a la izquierda y el botón «Atacar» abajo a la derecha (tecla F; «Esconderse» se corre a su izquierda). Acertar muestra «¡Lo derribaste!» y la criatura queda de rodillas (`stun`) 10 s; fallar vacía el botón y muestra la cuenta de 5 s. Modelo `art-source/cuchillo/build_cuchillo.py` → `public/models/cuchillo.glb` (72 triángulos, 11 KB). En el conejo va a escala 1,5 para que se lea como en la referencia. Su metal se baja a 0,55 en el juego porque sin mapa de entorno se veía negro.
- Repositorio: https://github.com/claudioacordova-max/conejo-asesino. Cloudflare Workers Builds conectado: cada push a `main` se publica solo.
