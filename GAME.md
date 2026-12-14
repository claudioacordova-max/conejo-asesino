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
- Percepción (aprobada el 2026-12-14; reemplaza a «las criaturas saben siempre dónde está» cuando se implemente): las criaturas no saben dónde estás. Patrullan, sospechan e investigan lo que oyen o entreven, cazan cuando te ven y buscan cuando te pierden. Ven en un cono hacia donde miran, más lejos con luz y mucho menos a oscuras, y la detección no es instantánea. Oyen tus pasos según tu ritmo: sigilo casi en silencio, caminar algo, correr mucho, y también armarios y estocadas. El ruido rodea las paredes.
- Sin ayudas en pantalla sobre ruido o visibilidad (ni ondas ni ojo). El jugador lo entiende por el sonido real: el volumen y el tipo de tus pasos cambian con el ritmo. Las criaturas emiten un sonido al sospechar y otro al detectarte.
- Modo desarrollador (no visible al jugador): pestañas con información de depuración para comprobar que las mecánicas y los números se cumplen.
- Coordinación: cuando una criatura te ve, grita y todas comparten tu posición y dirección; la información caduca si nadie te ve. Se reparten roles para no entrar por el mismo lado: la que te vio caza, otra corta por donde vas a pasar y otra bloquea otra salida de la sala. Nunca se cierran todas las salidas; la que bloquea entra después de un rato. Con la llave, el oso vigila el recibidor. Si te pierden, revisan salas distintas; si estás escondido y no te vieron entrar, se van de la sala y te dejan una ventana para escapar.
- Linterna: se enciende y apaga con un botón y empieza encendida. Encendida ves, pero te delata: te ven desde más lejos y, si el haz ilumina algo que una criatura mira, sospecha. Apagada casi no ves, pero solo te detectan de muy cerca. Quieto a oscuras con la linterna apagada es un escondite suave (no invisible). Los ojos de las criaturas brillan un poco en la oscuridad.
- Pilas: la batería solo se gasta con la linterna encendida. Con poca batería la luz se debilita y parpadea. Hay 2 o 3 pilas por partida en lugares al azar.
- Guardia: tres ritmos según el empuje del joystick (sigilo agachado, caminar, correr). Sostiene la linterna firme con el brazo derecho, apuntando hacia donde mira la cámara.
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

- Percepción, luz y pilas (propuesta aprobada, para probar): cono de visión de 110°; con luz te ven hasta 12 m y a oscuras con la linterna apagada a 3–4 m (quieto, a 2 m); la detección tarda de 0,3 a 1 s según la distancia; los pasos se oyen a 0 m en sigilo, 3 m al caminar y 8 m al correr; la información compartida caduca a los 10 s sin verte; una pila dura 90 s encendida y se empieza con una; sigilo 1,5 m/s, caminar 3 m/s, correr 4 m/s.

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

Etapas de persecución, linterna y oscuridad (aprobadas el 2026-12-14; las implementa el CLI de Claude con Opus en esfuerzo medio, una etapa por encargo):

11. [x] Percepción: estados de alerta, cono de visión con detección gradual, ruido de pasos por la cuadrícula. Modo desarrollador con pestañas de depuración.
12. [x] Sonido: pasos que cambian con el ritmo, sonidos de sospecha y de alerta de las criaturas.
13. [ ] Guardia: sigilo, caminar y correr (animación de caminar agachado); linterna firme que apunta con la cámara; botón para encenderla y apagarla.
14. [ ] Luz y oscuridad: distancias de detección según la luz, la linterna delata, ojos que brillan, pilas y barra de batería.
15. [ ] Coordinación: información compartida, roles para cazar, cortar y bloquear, búsqueda repartida y salida de la sala cuando te escondes.

## Estado

<!-- Del agente. Breve: qué se puede jugar ahora y problemas conocidos. -->

- Jugable: título → calle de noche frente al «Edificio Miraflores» → al entrar, la puerta se cierra y el objetivo pasa a «Busca la llave». La llave brilla sobre una de 6 mesas o escritorios, elegida al azar en cada partida (pasillo norte, archivo, sala de reuniones, oficina abierta, mantenimiento y oficina del jefe). Con la llave, la puerta se reabre («Sal por la puerta principal») y salir a la calle da «Escapaste». Si una criatura te alcanza, ataca, el guardia se cubre y aparece «Te atraparon». Interior: recibidor, mantenimiento (antes bodega), oficina del jefe, archivo (A1), sala vacía con cajas (A2, conejo), sala de reuniones (B1, gato), oficina abierta (B2) y pasillos en bucle (`src/game/level.ts`; muebles en `src/game/rooms.ts`).
- Esconderse: junto a un escritorio (4: tres en la oficina abierta y uno en la del jefe) o un armario (6: archivo, sala de reuniones, mantenimiento, oficina del jefe y uno a media altura de cada pasillo lateral largo, oeste y este) aparece el botón redondo «Esconderse» abajo a la derecha (tecla E en escritorio); ya no avisa si una criatura te ve (regla «Sin ayudas en pantalla»). Bajo el escritorio la vista queda baja; en el armario, entre rejillas; se puede girar un poco la vista. Las puertas del armario se abren al entrar, al salir y cuando te sacan.
- Percepción (etapa 11, `src/game/perception.ts`; reemplaza al «saben siempre dónde estás» y a los 3 s de gracia al salir del escondite): al despertar las criaturas patrullan sin saber dónde estás. Estados: patrulla (caminan de una celda al azar a otra), sospecha (caminan al punto que entrevieron u oyeron), caza (corren hacia ti mientras te ven y luego al último punto; si te oyen correr mientras cazan, siguen el ruido), búsqueda (caminan 8 s alrededor del último punto, a 3 celdas, y vuelven a patrullar). Vista: cono de 110°, 12 m, línea libre; el medidor se llena en 0,3 s hasta 2 m y en 1 s a 12 m (lineal), se vacía en 2 s; a la mitad, sospecha; lleno, caza. Oído: sigilo 0 m (hasta 1,5 m/s), caminar 3 m (hasta 3 m/s), correr 8 m; la distancia es la línea recta si no hay pared y si no el camino por la cuadrícula (pasos BFS × 2 m menos una celda). Oír solo da sospecha. Escondites: solo te sacan las que te ven entrar cazando o con el medidor a la mitad o más; las demás buscan. El oso revisa armarios y el gato escritorios a menos de 3 m, como antes. Tras el aturdido, la criatura va en sospecha al punto donde la apuñalaron.
- Números provisionales nuevos del agente (en `PARAMS`, `src/game/perception.ts`): ruido de entrar o salir de un armario 5 m, de un escritorio 2 m, estocada 6 m; vaciado del medidor 2 s; «de cerca» hasta 2 m; llegar a un punto a 0,6 m.
- Decisiones técnicas: la percepción es un módulo puro (`perceive()` por criatura y fotograma; sin Three.js ni store), probado con node. El alcance de la vista pasa por `viewRangeFor(criatura, posición, objetivo)` para que la etapa 14 lo module con la luz. El ruido usa los campos BFS en caché de `chase.ts` (`pathCells`): todas las criaturas comparten el campo de la celda del guardia, y solo se calcula si la distancia recta ya cabe en el radio. Los ruidos puntuales (escondite, estocada) son una cola corta que cada criatura lee una vez.
- Modo desarrollador (`?dev` en la URL, también en producción; `src/dev/`, se carga en un trozo aparte solo con la bandera): panel plegable a la izquierda, entre el icono del cuchillo y el joystick, con pestañas Criaturas (estado, medidor, te ve, te oyó, último punto, objetivo, velocidad, alcance), Guardia (ritmo, radio de ruido, velocidad), Parámetros (todos los números de `PARAMS` y la velocidad de caza de cada criatura, editables en vivo) y Registro (eventos con tiempo). Casillas para dibujar en 3D los conos (color por estado), el círculo de ruido del guardia y el último ruido puntual, y los puntos (último conocido en rombo alto del color del estado, objetivo en rombo blanco bajo). Con `?dev`, `window.__game` y `window.__guard` existen también en producción. Para añadir pestañas en las etapas siguientes: `DEV_TABS` en `src/dev/tabs.tsx`; para registrar eventos: `debugLog()` de `src/game/debug.ts`.
- Problemas conocidos de la etapa 11: falta probarla en el navegador y en el teléfono. El círculo de ruido dibujado es la distancia recta; las criaturas miden por el camino, así que detrás de una pared oyen menos de lo que muestra el círculo.
- Sonido (etapa 12, `src/audio/`): todo sintetizado con Web Audio (ruido filtrado, envolventes, osciladores), sin archivos ni dependencias. Pasos del guardia: uno por cada medio ciclo de `walk` o `run` (siguen la animación y su `timeScale`); el ritmo sale de `paceFor` de la percepción: sigilo un roce casi inaudible, caminar pasos claros con cuerpo grave, correr pisadas fuertes y brillantes con un segundo golpe de punta; cada paso varía ±20 % en volumen y ±15 % en tono. Criaturas, con sonido posicional desde la cámara: al pasar a sospecha (desde patrulla, búsqueda o al levantarse) dos olfateos y un murmullo grave; al pasar a caza o ir a sacarte del escondite, un chillido corto distorsionado; al ser apuñaladas, golpe, cartón que cruje y un quejido. Tono por criatura: conejo 1, gato 1,45 (agudo), oso 0,55 (casi un rugido). Pasos de cartón de las criaturas solo a menos de 9 m. Además: escritorio (roce y golpecito), armario al entrar (crujido de puerta, ropa, portazo) y al salir (pestillo, crujido), estocada (silbido), golpe al ser atrapado (golpe grave y acorde disonante), llave (tintineo), cuchillo (metal) y un ambiente muy tenue de edificio (zumbido de red, fluorescente que oscila, rumor grave) solo dentro. Volumen en la pausa: − / Sonido N % (tocar silencia) / +, en pasos de 10 %, guardado en el navegador.
- Decisiones técnicas del sonido: un `AudioContext` que se crea y se reanuda en el primer toque o tecla (con un búfer mudo para iOS) y se suspende en pausa y con la pestaña oculta; mientras está suspendido no se encola nada. Cadena: sonidos → compresor → volumen general (cuadrático) → altavoces. Las voces salen del gancho `modeHooks` de `setMode` (`perception.ts`) y la lógica de qué suena y cuándo está en `src/audio/cues.ts`, puro y probado en node (tabla de transiciones, enfriamiento, cadencia con la duración real de los clips, umbrales de ritmo y atenuación). Para no repetir: la misma voz de la misma criatura espera 4 s (sospecha) o 2,5 s (detección). Posicional: `PannerNode` con modelo inverso (completo hasta 2 m, 0,43 a 4 m, 0,2 a 8 m, 0,13 a 12 m); si hay pared entre la criatura y el guardia, el sonido se apaga con un pasabajos de 700 Hz y baja al 70 %. Los eventos del guardia (escondite, estocada, llave, cuchillo, atrapado) se leen de los cambios del store; no se tocó la lógica de juego. Pestaña «Sonido» en `?dev`: estado del audio y volumen, último sonido (origen, distancia, tras pared, volumen efectivo aproximado), ritmo y pasos por segundo, los últimos 8 sonidos y botones para escuchar cada uno con la criatura y la posición elegidas (◉ = posicional).
- Problemas conocidos del sonido: no se ha escuchado todavía (hecho sin navegador ni altavoces); los timbres y volúmenes son a ojo y hay que ajustarlos al oído, sobre todo el crujido del armario y el chillido, los más difíciles de sintetizar creíbles. En la pausa el audio está suspendido, así que el cambio de volumen se oye al continuar. Los pasos caen en la fase 0 y 0,5 del clip, que puede no coincidir con el apoyo exacto del pie. Entre 2,4 y 3 m/s la animación ya es `run` pero el ritmo es caminar, y la cadencia baja un poco (unos 2,5 pasos/s frente a 3,1 a 2,2 m/s); la etapa 13 rehace los ritmos. En iPhone con el interruptor de silencio activado Safari puede callar el Web Audio.
- Muebles: tres kits de Blender hechos en paralelo por Gemini (`art-source/kit_oficina`, `kit_archivo`, `kit_mantenimiento` → `public/models/kit_*.glb`; 2.602, 2.920 y 2.880 triángulos; 271, 327 y 386 KB; un material y una textura por kit). Cada kit se fusiona en una sola malla al cargar (3 llamadas de dibujo más las puertas de los armarios). Joystick a la izquierda, cámara arrastrando a la derecha; WASD en escritorio.
- Conejo: modelo de Blender (`art-source/conejo/build_conejo.py` → `public/models/conejo.glb`, 972 triángulos, 344 KB, animaciones `idle`, `walk`, `run`, `attack`, `stun`; con el cuchillo: 1.044 triángulos, 375 KB). - Gato (2,3 m, 1.012 triángulos, 364 KB) y oso (2,4 m, 1.048 triángulos, 377 KB): mismo esqueleto y animaciones que el conejo (`idle`, `walk`, `run`, `attack`, `stun`); Componente común `src/scene/Creature.tsx`.
- Persecución: cada criatura espera en su habitación (conejo en A2, gato en B1, oso en la oficina) y luego se mueve por el camino más corto de la cuadrícula (`src/game/chase.ts`): corre (`run`) al cazar o ir a sacarte, camina (`walk`) en patrulla, sospecha y búsqueda.
- Guardia: modelo de Blender (`art-source/guardia/build_guardia.py` → `public/models/guardia.glb`, 2.230 triángulos, 411 KB, animaciones `idle`, `walk`, `run`, `caught`, `stab`; hueso `cuchillo_mano`). Pasa de `idle` a `walk` o `run` según cuánto se empuja el joystick (la velocidad ahora es proporcional al empuje, hasta 4 m/s). Su linterna lleva una luz real. `caught` se reproduce al ser alcanzado.
- Decisiones provisionales del agente: letrero «Edificio Miraflores», puerta que se cierra sola, 5 lámparas apagadas y 2 que parpadean, luz tenue sobre el guardia.
- Rendimiento en escritorio con GPU Intel (antes de los muebles): 20–26 llamadas de dibujo, unos 7.700 triángulos, 5 luces puntuales. Los muebles suman unos 25.000 triángulos y unas 11 llamadas de dibujo; falta medirlo en un teléfono (`?fps`).
- Cuchillo: el conejo lo lleva siempre en la mano derecha (en alto en `idle`, puñalada en `attack`). El guardia puede encontrar otro sobre una de las 6 mesas (nunca la de la llave): brilla y gira; al recogerlo aparece en su mano izquierda, un icono arriba a la izquierda y el botón «Atacar» abajo a la derecha (tecla F; «Esconderse» se corre a su izquierda). Acertar muestra «¡Lo derribaste!» y la criatura queda de rodillas (`stun`) 10 s; fallar vacía el botón y muestra la cuenta de 5 s. Modelo `art-source/cuchillo/build_cuchillo.py` → `public/models/cuchillo.glb` (72 triángulos, 11 KB). En el conejo va a escala 1,5 para que se lea como en la referencia. Su metal se baja a 0,55 en el juego porque sin mapa de entorno se veía negro.
- Repositorio: https://github.com/claudioacordova-max/conejo-asesino. Cloudflare Workers Builds conectado: cada push a `main` se publica solo.
