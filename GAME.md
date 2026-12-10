# Conejo Asesino (título de trabajo)

Documento vivo del juego en modo ágil. Las secciones **del diseñador** solo cambian cuando el diseñador lo pide o lo aprueba; el agente nunca altera en silencio sus reglas ni sus números. Las secciones **del agente** las mantiene el agente al día.

## Idea

<!-- Del diseñador. 1–3 líneas: qué es el juego y qué debe sentir quien juega. -->

Juego de terror en tercera persona para celular: un conejo asesino te persigue y tienes que escapar.

## Reglas

<!-- Del diseñador. Reglas del juego, una por línea. -->

- Vista en tercera persona.
- El enemigo es un conejo asesino que persigue al jugador (aspecto según la imagen de referencia que enviará el diseñador).

## Números

<!-- Del diseñador. Valores de balance (vidas, tiempos, costes, velocidades...). -->

Sin definir. Valores provisionales del agente, solo para poder moverse: velocidad al caminar 4 m/s.

## Preguntas abiertas

<!-- Del diseñador. Lo que aún no está decidido; el agente puede añadir preguntas, pero no las responde por su cuenta. -->

- Aspecto del conejo: pendiente de la imagen de referencia.
- ¿Cómo se gana o se pierde? (sobrevivir un tiempo, llegar a una salida, encontrar objetos...)
- ¿Qué pasa si el conejo te alcanza? (muerte inmediata, vidas, golpes)
- ¿Velocidades del jugador y del conejo? ¿Hay carrera o resistencia?
- ¿Escenario? Se dejó un bosque de noche con niebla como punto de partida.
- ¿Orientación? Se eligió horizontal (`mobile-landscape`), lo habitual en tercera persona con joystick; se puede cambiar a vertical.

## Plan actual

<!-- Del agente. Lista corta y ordenada de bloques jugables del encargo en curso; se marca cada bloque al publicarlo. -->

1. [x] Escena base: bosque nocturno con niebla, personaje provisional, joystick táctil, cámara en tercera persona orbitable.
2. [ ] Conejo enemigo (tras recibir la imagen de referencia).

## Estado

<!-- Del agente. Breve: qué se puede jugar ahora y problemas conocidos. -->

- Jugable: título → caminar por el bosque con el joystick (mitad izquierda; aparece donde se apoya el pulgar) y girar la cámara arrastrando en la mitad derecha. Árboles con colisión y límite del mapa. Contador de tiempo y pausa. En escritorio, WASD/flechas para probar.
- Sin enemigo ni condición de fin todavía (Terminar partida en la pausa lleva a la pantalla de fin).
- Repositorio: https://github.com/claudioacordova-max/conejo-asesino. Falta conectar Cloudflare Workers Builds (Worker `conejo-asesino`, build `npm run build`, deploy `npx wrangler deploy`).
