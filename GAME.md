# Conejo Asesino (título de trabajo)

Documento vivo del juego en modo ágil. Las secciones **del diseñador** solo cambian cuando el diseñador lo pide o lo aprueba; el agente nunca altera en silencio sus reglas ni sus números. Las secciones **del agente** las mantiene el agente al día.

## Idea

<!-- Del diseñador. 1–3 líneas: qué es el juego y qué debe sentir quien juega. -->

Juego de terror en tercera persona para celular. Eres un guardia de seguridad que llega a cuidar un edificio; dentro, distintas criaturas te persiguen y tienes que escapar.

## Reglas

<!-- Del diseñador. Reglas del juego, una por línea. -->

- Vista en tercera persona.
- Las criaturas persiguen al guardia; si una lo alcanza, pierde.
- Hay una llave encima de una mesa al fondo del edificio; con la llave puede salir por la puerta principal y gana.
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
- Te alcanzan a 0,85 m. La llave se recoge a 1,3 m de la mesa.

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

## Estado

<!-- Del agente. Breve: qué se puede jugar ahora y problemas conocidos. -->

- Jugable: título → calle de noche frente al «Edificio Miraflores» → al entrar, la puerta se cierra y el objetivo pasa a «Busca la llave al fondo del edificio». La llave brilla sobre una mesa al final del pasillo central (pasillo norte). Con la llave, la puerta se reabre («Sal por la puerta principal») y salir a la calle da «Escapaste». Si una criatura te alcanza, ataca, el guardia se cubre y aparece «Te atraparon». Interior: recibidor, bodega, oficina, cuatro habitaciones y pasillos en bucle (`src/game/level.ts`). Joystick a la izquierda, cámara arrastrando a la derecha; WASD en escritorio.
- Conejo: modelo de Blender (`art-source/conejo/build_conejo.py` → `public/models/conejo.glb`, 972 triángulos, 344 KB, animaciones `idle`, `walk`, `run`, `attack`). - Gato (2,3 m, 1.012 triángulos, 364 KB) y oso (2,4 m, 1.048 triángulos, 377 KB): mismo esqueleto y animaciones que el conejo (`idle`, `walk`, `run`, `attack`); Componente común `src/scene/Creature.tsx`.
- Persecución: cada criatura espera en su habitación (conejo en A2, gato en B1, oso en la oficina) y luego te busca siempre por el camino más corto de la cuadrícula (`src/game/chase.ts`), corriendo con su animación `run`.
- Guardia: modelo de Blender (`art-source/guardia/build_guardia.py` → `public/models/guardia.glb`, 2.230 triángulos, 411 KB, animaciones `idle`, `walk`, `run`, `caught`). Pasa de `idle` a `walk` o `run` según cuánto se empuja el joystick (la velocidad ahora es proporcional al empuje, hasta 4 m/s). Su linterna lleva una luz real. `caught` se reproduce al ser alcanzado.
- Decisiones provisionales del agente: letrero «Edificio Miraflores», puerta que se cierra sola, 5 lámparas apagadas y 2 que parpadean, luz tenue sobre el guardia.
- Rendimiento en escritorio con GPU Intel: 20–26 llamadas de dibujo, unos 7.700 triángulos, 5 luces puntuales. Falta medirlo en un teléfono.
- Repositorio: https://github.com/claudioacordova-max/conejo-asesino. Falta conectar Cloudflare Workers Builds (Worker `conejo-asesino`, build `npm run build`, deploy `npx wrangler deploy`).
