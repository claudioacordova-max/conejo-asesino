import { Fragment, useState, type ReactNode } from 'react'
import {
  SOUNDS,
  audioState,
  contextState,
  nearGuard,
  playSound,
  stepRate,
  useSound,
  type SoundId,
  type SoundLog,
} from '../audio/engine'
import { ALLY, ally, allyReady, gift } from '../game/ally'
import { DEFEAT, PHASE_LABEL, VICTORY, beatAt, ending, phaseNow, startDance, startVictory } from '../game/ending'
import { musicPosition } from '../audio/engine'
import { BATTERY, beamFactor } from '../game/battery'
import { beam } from '../game/controls'
import { ALLY_KINDS, ALLY_ROOMS, allyForce, type AllyKind, type AllyRoom } from '../game/items'
import { ITEM_SPOTS, type Point } from '../game/level'
import { LIGHT, guardLight, lightClock, rangeForLight } from '../game/light'
import { PACE } from '../game/pace'
import { GATE, PACK, gate, heldExits, pack } from '../game/pack'
import { PARAMS, beamBetrayal, brains, guardNoise, type CreatureName } from '../game/perception'
import { playerPosition } from '../game/senses'
import { useGame } from '../game/store'
import { zoneAt, zoneById } from '../game/zones'
import { CREATURES } from '../scene/Creature'
import { MODE_COLOR, MODE_LABEL, ROLE_COLOR, ROLE_LABEL, clearLog, eventLog } from './devState'

// Developer mode tabs. Each one reads the live game state when the panel redraws (a few times per second).
// Later stages add their own tabs here (sound, light, coordination): push a DevTab onto DEV_TABS.
export type DevTab = { id: string; label: string; render: () => ReactNode }

const NAMES: CreatureName[] = ['conejo', 'gato', 'oso']
const pt = (p: Point | null | undefined) => (p ? `(${p.x.toFixed(1)}, ${p.z.toFixed(1)})` : '—')
const now = () => useGame.getState().elapsed
const deg = (r: number) => Math.round((Math.atan2(Math.sin(r), Math.cos(r)) * 180) / Math.PI)

function CreaturesTab() {
  return (
    <div className="dev-creatures">
      {NAMES.map((n) => {
        const b = brains[n]
        if (!b) return null
        const heardAgo = b.heard ? now() - b.heard.at : Infinity
        return (
          <section key={n} className="dev-card">
            <header>
              <strong>{n}</strong>
              <span className="dev-mode" style={{ color: MODE_COLOR[b.mode] }}>
                {MODE_LABEL[b.mode]}
              </span>
            </header>
            <div className="dev-meter" title="detección">
              <span style={{ width: `${b.meter * 100}%`, background: MODE_COLOR[b.mode] }} />
              <i style={{ left: `${PARAMS.suspectAt * 100}%` }} />
            </div>
            <dl>
              <dt>detección</dt>
              <dd>{Math.round(b.meter * 100)} %</dd>
              <dt>te ve</dt>
              <dd className={b.sees ? 'dev-yes' : ''}>{b.sees ? 'sí' : 'no'}</dd>
              <dt>te oyó</dt>
              <dd className={b.hearing ? 'dev-yes' : ''}>
                {b.hearing ? 'ahora' : heardAgo < Infinity ? `hace ${heardAgo.toFixed(1)} s` : 'no'} {b.heard && pt(b.heard)}
              </dd>
              <dt>último punto</dt>
              <dd>{pt(b.lastKnown)}</dd>
              <dt>objetivo</dt>
              <dd>{pt(b.goal)}</dd>
              <dt>velocidad</dt>
              <dd>{b.speed.toFixed(1)} m/s</dd>
              <dt>alcance vista</dt>
              <dd>{b.viewRange.toFixed(1)} m</dd>
              <dt>posición</dt>
              <dd>{pt(b)}</dd>
            </dl>
          </section>
        )
      })}
      {NAMES.every((n) => !brains[n]) && <p className="dev-empty">Sin criaturas todavía.</p>}
    </div>
  )
}

function GuardTab() {
  const s = useGame.getState()
  return (
    <dl>
      <dt>ritmo</dt>
      <dd>{guardNoise.pace}</dd>
      <dt>empuje</dt>
      <dd>
        <span className="dev-meter dev-push" title="empuje del joystick">
          <span style={{ width: `${guardNoise.push * 100}%` }} />
          {[PACE.pushMin, PACE.pushWalk, PACE.pushRun].map((t) => (
            <i key={t} style={{ left: `${t * 100}%` }} />
          ))}
        </span>
        {guardNoise.push.toFixed(2)}
      </dd>
      <dt>velocidad</dt>
      <dd>{guardNoise.speed.toFixed(2)} m/s</dd>
      <dt>radio de ruido</dt>
      <dd>{guardNoise.radius} m</dd>
      <dt>linterna</dt>
      <dd className={s.flashlightOn ? 'dev-yes' : ''}>{s.flashlightOn ? 'encendida' : 'apagada'}</dd>
      <dt>haz</dt>
      <dd>
        yaw {deg(beam.yaw)}° (cuerpo {beam.rel >= 0 ? '+' : ''}
        {deg(beam.rel)}°{beam.atLimit ? ', en el tope' : ''}) · pitch {deg(beam.pitch)}°
      </dd>
      <dt>escondido</dt>
      <dd>{s.hiddenIn === null ? 'no' : `sí (${s.hiddenIn})`}</dd>
      <dt>posición</dt>
      <dd>{pt(playerPosition)}</dd>
      <dt>tiempo</dt>
      <dd>{s.elapsed.toFixed(1)} s</dd>
    </dl>
  )
}

const PARAM_LABELS: [keyof typeof PARAMS, string][] = [
  ['viewRange', 'vista con luz (m)'],
  ['coneDeg', 'cono (°)'],
  ['fillNear', 'detección de cerca (s)'],
  ['fillFar', 'detección en el límite (s)'],
  ['nearDist', '«de cerca» hasta (m)'],
  ['drainTime', 'vaciado del medidor (s)'],
  ['suspectAt', 'sospecha desde (0–1)'],
  ['noiseStealth', 'ruido sigilo (m)'],
  ['noiseWalk', 'ruido caminar (m)'],
  ['noiseRun', 'ruido correr (m)'],
  ['noiseWardrobe', 'ruido armario (m)'],
  ['noiseDesk', 'ruido escritorio (m)'],
  ['noiseStab', 'ruido estocada (m)'],
  ['searchTime', 'búsqueda (s)'],
  ['searchRadius', 'radio de búsqueda (celdas)'],
  ['creatureWalk', 'criaturas caminando (m/s)'],
]

const LIGHT_LABELS: [keyof typeof LIGHT, string][] = [
  ['darkRange', 'vista a oscuras, moviéndose (m)'],
  ['darkSneak', 'vista a oscuras, en sigilo (m)'],
  ['darkStill', 'vista a oscuras, quieto (m)'],
  ['beamReach', 'alcance del haz que delata (m)'],
  ['beamSpread', 'muestras laterales del haz (rad)'],
  ['beamNotice', 'mirar la luz antes de sospechar (s)'],
  ['spotLitAbove', 'mancha ignorada con luz de zona ≥ (0–1)'],
]

const BATTERY_LABELS: [keyof typeof BATTERY, string][] = [
  ['seconds', 'duración de una pila (s)'],
  ['low', 'batería baja bajo (0–1)'],
  ['maxSpare', 'pilas de repuesto máx.'],
  ['warnEvery', 'aviso de batería baja cada (s)'],
]

function LightTab() {
  const s = useGame.getState()
  const pct = (v: number) => `${Math.round(v * 100)} %`
  const lastBeam = beamBetrayal.last
  return (
    <div className="dev-light">
      <dl>
        <dt>luz de la zona</dt>
        <dd>
          <span className="dev-meter" title="luz de la zona">
            <span style={{ width: `${guardLight.zone * 100}%`, background: '#ffd27a' }} />
          </span>
          {guardLight.zone.toFixed(2)} {guardLight.zone >= 0.5 ? '(iluminada)' : guardLight.zone > 0 ? '(penumbra)' : '(oscura)'}
        </dd>
        <dt>linterna</dt>
        <dd className={guardLight.beamOn ? 'dev-yes' : ''}>
          {guardLight.beamOn ? `encendida · haz ${pct(beamFactor(s.battery, lightClock.t))}` : s.flashlightOn ? 'sin carga' : 'apagada'}
        </dd>
        <dt>luz para los ojos</dt>
        <dd>
          {guardLight.lit.toFixed(2)} · {guardNoise.pace}
        </dd>
        <dt>alcance que resulta</dt>
        <dd>{rangeForLight(guardLight.lit, guardNoise.pace, PARAMS.viewRange).toFixed(2)} m</dd>
        {NAMES.map((n) => {
          const b = brains[n]
          return (
            <Fragment key={n}>
              <dt>{n}</dt>
              <dd className={b?.beamSees ? 'dev-yes' : ''}>
                {b
                  ? `vista ${b.viewRange.toFixed(1)} m · ${MODE_LABEL[b.mode]} · luz vista ${pct(b.beam)}${b.beamSees ? ' (mira la mancha)' : ''}`
                  : '—'}
              </dd>
            </Fragment>
          )
        })}
        <dt>muestras del haz</dt>
        <dd>{guardLight.samples.length ? guardLight.samples.map(pt).join(' ') : '—'}</dd>
        <dt>el haz delató</dt>
        <dd>
          {lastBeam
            ? `${lastBeam.name}, hace ${(now() - lastBeam.at).toFixed(1)} s · mancha ${pt(lastBeam.spot)} · guardia ${pt(lastBeam.from)} (${beamBetrayal.count} veces)`
            : 'todavía no'}
        </dd>
        <dt>batería</dt>
        <dd className={s.battery < BATTERY.low ? 'dev-warn' : ''}>
          <span className="dev-meter" title="batería">
            <span style={{ width: `${s.battery * 100}%`, background: s.battery < BATTERY.low ? '#ef4444' : '#ffd27a' }} />
            <i style={{ left: `${BATTERY.low * 100}%` }} />
          </span>
          {pct(s.battery)} · {(s.battery * BATTERY.seconds).toFixed(0)} s de luz
        </dd>
        <dt>repuesto</dt>
        <dd>
          {s.spareCells} {s.spareCells === 1 ? 'pila' : 'pilas'}
        </dd>
        <dt>pilas</dt>
        <dd>
          {s.cellSpots.length
            ? s.cellSpots.map((i) => `#${i} ${pt(ITEM_SPOTS[i])}${s.cellsTaken.includes(i) ? ' ✓' : ''}`).join(' · ')
            : '—'}
        </dd>
        <dt>llave / cuchillo</dt>
        <dd>
          #{s.keySpot} {pt(ITEM_SPOTS[s.keySpot])} · #{s.knifeSpot} {pt(ITEM_SPOTS[s.knifeSpot])}
        </dd>
      </dl>
      <div className="dev-sound-row">
        <button
          type="button"
          className="dev-small"
          onClick={() => useGame.setState((g) => ({ battery: Math.min(g.battery, BATTERY.low * 0.6) }))}
        >
          batería al 12 %
        </button>
        <button type="button" className="dev-small" onClick={() => useGame.setState({ battery: 0.02 })}>
          batería al 2 %
        </button>
        <button type="button" className="dev-small" onClick={() => useGame.setState({ battery: 1 })}>
          batería llena
        </button>
        <button
          type="button"
          className="dev-small"
          onClick={() => useGame.setState((g) => ({ spareCells: Math.min(BATTERY.maxSpare, g.spareCells + 1) }))}
        >
          + pila de repuesto
        </button>
      </div>
    </div>
  )
}

const PACK_LABELS: [keyof typeof PACK, string][] = [
  ['forget', 'avistamiento caduca a los (s)'],
  ['assignEvery', 'reparto de roles cada (s)'],
  ['blockWait', 'bloqueadora espera (s)'],
  ['routeCells', 'ruta prevista (celdas)'],
  ['cutMargin', 'cortadora gana por (s)'],
  ['doorPenalty', 'castigo misma puerta (celdas)'],
  ['commitDist', 'te ve tan cerca y sigue cazando (m)'],
  ['singleExitGap', 'sala de una salida: nadie corta a menos de (celdas)'],
  ['leaveCells', 'escondido: se alejan más allá de (celdas)'],
  ['guardSpeed', 'velocidad mínima supuesta del guardia (m/s)'],
]

function PackTab() {
  const s = pack.sighting
  const t = now()
  const s0 = useGame.getState()
  const here = zoneAt(playerPosition)
  const sz = s ? zoneAt(s) : undefined
  const roleOf = (n: CreatureName) => pack.roles[n]
  return (
    <div className="dev-pack">
      <dl>
        <dt>avistamiento</dt>
        <dd className={s && !s.lost ? 'dev-yes' : ''}>
          {s
            ? `${pt(s)} · hace ${(t - s.seenAt).toFixed(1)} s (caduca a los ${PACK.forget} s) · lo vio ${s.by}${s.lost ? ' · perdido, búsqueda repartida' : ''}`
            : 'ninguno'}
        </dd>
        {s && (
          <>
            <dt>rumbo</dt>
            <dd>
              {s.speed > 0.4 ? `${deg(Math.atan2(s.dx, -s.dz))}° (0 = norte) · ${s.speed.toFixed(1)} m/s` : 'quieto'} · ruta {pack.routeKind}{' '}
              ({pack.route.length} celdas)
            </dd>
            <dt>zona del avistamiento</dt>
            <dd>{sz?.label ?? '—'}</dd>
          </>
        )}
        <dt>tu zona</dt>
        <dd>{here?.label ?? '—'}</dd>
        <dt>salidas</dt>
        <dd>
          {here
            ? here.exits
                .map((e) => {
                  const by = (Object.keys(pack.roles) as CreatureName[]).find((n) => pack.roles[n]?.exit === e.id)
                  const tag =
                    pack.hunterExit === e.id ? ' (entra la cazadora)' : by ? ` (bloqueada: ${by}, ${ROLE_LABEL[pack.roles[by]!.role]})` : ''
                  return `${e.label}${tag}`
                })
                .join(' · ')
            : '—'}
        </dd>
        {here && sz === here && s && !s.lost && (
          <>
            <dt>equidad</dt>
            <dd className={pack.closedExits.length >= here.exits.length && here.exits.length > 1 ? 'dev-warn' : ''}>
              {pack.closedExits.length} de {here.exits.length} salidas tomadas
              {here.exits.length <= 1 ? ' (una sola salida: no se bloquea)' : ''}
            </dd>
          </>
        )}
        <dt>escondido</dt>
        <dd>
          {pack.hide
            ? `sí, en ${zoneById(pack.hide.zone)?.label ?? '—'} hace ${(t - pack.hide.at).toFixed(1)} s · se alejaron: ${
                Object.entries(pack.hide.left)
                  .map(([n, z]) => `${n} → ${zoneById(z)?.label}`)
                  .join(', ') || 'nadie todavía'
              } · revisaron: ${(Object.keys(pack.checked) as CreatureName[]).filter((n) => pack.checked[n]).join(', ') || 'nadie'}`
            : 'no'}
        </dd>
        <dt>con la llave</dt>
        <dd>{s0.hasKey ? 'sí: el oso vigila la puerta principal' : 'no'}</dd>
      </dl>
      {NAMES.map((n) => {
        const b = brains[n]
        if (!b) return null
        const r = roleOf(n)
        const search = pack.search[n]
        return (
          <section key={n} className="dev-card">
            <header>
              <strong>{n}</strong>
              <span className="dev-mode" style={{ color: r ? ROLE_COLOR[r.role] : MODE_COLOR[b.mode] }}>
                {r ? ROLE_LABEL[r.role] : MODE_LABEL[b.mode]}
              </span>
            </header>
            <dl>
              <dt>objetivo</dt>
              <dd>
                {r
                  ? `${r.target} · ${pt(r.role === 'cazadora' ? b.lastKnown : r.goal)}`
                  : b.mode === 'search' && b.searchZone
                    ? `revisa ${zoneById(b.searchZone)?.label} hasta ${Math.max(0, b.searchUntil - t).toFixed(0)} s`
                    : pt(b.goal)}
              </dd>
              {r?.role === 'bloqueadora' && (
                <>
                  <dt>espera</dt>
                  <dd>
                    {r.entered
                      ? 'ya entró'
                      : r.arrivedAt !== null
                        ? `${(t - r.arrivedAt).toFixed(1)} de ${PACK.blockWait} s`
                        : 'llegando'}
                  </dd>
                </>
              )}
              <dt>búsqueda repartida</dt>
              <dd>{search ? `${zoneById(search)?.label}${b.mode === 'search' ? '' : ' (terminada)'}` : '—'}</dd>
              <dt>zona</dt>
              <dd>{zoneAt(b)?.label ?? '—'}</dd>
            </dl>
          </section>
        )
      })}
    </div>
  )
}

const ALLY_LABELS: [keyof typeof ALLY, string][] = [
  ['react', 'reacciona a (m)'],
  ['leash', 'se aleja del puesto hasta (m)'],
  ['hitTime', 'el golpe llega a los (s)'],
  ['attackTime', 'duración del golpe (s)'],
  ['rest', 'descanso tras acertar (s)'],
  ['strikeAt', 'empieza a golpear a (m)'],
  ['hitReach', 'el golpe alcanza hasta (m)'],
  ['missRecover', 'se repone tras fallar (s)'],
  ['runSpeed', 'velocidad al acercarse (m/s)'],
  ['walkSpeed', 'velocidad al volver (m/s)'],
]
const GATE_LABELS: [keyof typeof GATE, string][] = [
  ['release', 'fuera de la sala cuenta tras (s)'],
  ['waitCells', 'esperan a (celdas) de la salida'],
]
const ALLY_STATE_LABEL: Record<string, string> = {
  guardia: 'de guardia',
  acercandose: 'acercándose',
  golpeando: 'golpeando',
  volviendo: 'volviendo',
  descansando: 'descansando',
  dando: 'dándote la pila',
}

function AlliesTab() {
  const t = now()
  const s = useGame.getState()
  const zone = zoneById(ally.room)
  const here = zoneAt(playerPosition)
  const restLeft = ally.state === 'descansando' || (ally.state === 'volviendo' && ally.longRest) ? ally.readyAt - t : 0
  const recover = ally.state === 'volviendo' && !ally.longRest && ally.readyAt > t ? ally.readyAt - t : 0
  const restart = () => useGame.getState().start()
  const [, redraw] = useState(0)
  const force = (k: Partial<typeof allyForce>) => {
    Object.assign(allyForce, k)
    redraw((n) => n + 1)
  }
  return (
    <div className="dev-allies">
      <dl>
        <dt>aliado</dt>
        <dd>
          {ally.kind} · {zone?.label ?? ally.room}
          {allyForce.kind || allyForce.room ? ' (forzado)' : ''}
        </dd>
        <dt>estado</dt>
        <dd className={allyReady() ? 'dev-yes' : 'dev-warn'}>
          {ALLY_STATE_LABEL[ally.state]}
          {ally.target ? ` · ${ally.target}` : ''}
          {allyReady() ? ' (listo)' : ' (no protege)'}
        </dd>
        <dt>descanso restante</dt>
        <dd>{restLeft > 0 ? `${restLeft.toFixed(1)} de ${ALLY.rest} s` : recover > 0 ? `se repone ${recover.toFixed(1)} s (falló)` : '—'}</dd>
        <dt>posición</dt>
        <dd>
          {pt(ally)} · puesto {pt(ally.post)} · a {Math.hypot(ally.x - ally.post.x, ally.z - ally.post.z).toFixed(2)} m
        </dd>
        <dt>golpes</dt>
        <dd>
          {ally.hits} derribos · {ally.misses} fallos
        </dd>
        <dt>último</dt>
        <dd>{ally.last || '—'}</dd>
        <dt>tú</dt>
        <dd>
          {here?.label ?? '—'}
          {here?.id === ally.room ? ' (en su sala)' : ''}
          {s.hiddenIn !== null ? ', escondido' : ''}
        </dd>
        <dt>un enemigo a la vez</dt>
        <dd className={gate.active ? 'dev-yes' : ''}>{gate.active ? 'activo' : 'no (falta el guardia en la sala o el aliado descansa)'}</dd>
        <dt>tiene permiso</dt>
        <dd>{gate.admitted ? `${gate.admitted} (desde hace ${(t - gate.admittedAt).toFixed(1)} s)` : '—'}</dd>
        <dt>esperan fuera</dt>
        <dd>
          {(Object.keys(gate.waiting) as CreatureName[])
            .map((n) => {
              const w = gate.waiting[n]!
              const e = zone?.exits.find((x) => x.id === w.exit)
              return `${n} → ${e?.label ?? w.exit} ${pt(w.at)}`
            })
            .join(' · ') || '—'}
        </dd>
        {zone && (
          <>
            <dt>salidas tomadas</dt>
            <dd>
              {heldExits(zone).size} de {zone.exits.length}
            </dd>
          </>
        )}
        {NAMES.map((n) => {
          const b = brains[n]
          return (
            <Fragment key={n}>
              <dt>{n}</dt>
              <dd>{b ? `${MODE_LABEL[b.mode]} · ${zoneAt(b)?.label ?? '—'}${gate.admitted === n ? ' · con permiso' : gate.waiting[n] ? ' · espera' : ''}` : '—'}</dd>
            </Fragment>
          )
        })}
      </dl>
      <div className="dev-sound-row">
        {([null, ...ALLY_KINDS] as (AllyKind | null)[]).map((k) => (
          <button key={k ?? 'azar'} type="button" className={`dev-small${allyForce.kind === k ? ' is-active' : ''}`} onClick={() => force({ kind: k })}>
            {k ?? 'aliado al azar'}
          </button>
        ))}
      </div>
      <div className="dev-sound-row">
        {([null, ...ALLY_ROOMS] as (AllyRoom | null)[]).map((r) => (
          <button key={r ?? 'azar'} type="button" className={`dev-small${allyForce.room === r ? ' is-active' : ''}`} onClick={() => force({ room: r })}>
            {r ? (zoneById(r)?.label ?? r) : 'sala al azar'}
          </button>
        ))}
      </div>
      <div className="dev-sound-row">
        <button type="button" className="dev-small" onClick={restart}>
          reiniciar la partida
        </button>
      </div>
      <dl>
        <dt>pila del aliado</dt>
        <dd className={s.allyGave ? 'dev-yes' : gift.pending ? 'dev-warn' : ''}>
          {s.allyGave ? 'dada' : gift.flyAt !== null ? 'en el aire' : ally.state === 'dando' ? 'gesto' : gift.pending ? 'pendiente (te vio ocupado)' : 'sin dar'}
        </dd>
        <dt>pila, último</dt>
        <dd>{gift.last || '—'}</dd>
      </dl>
      <div className="dev-sound-row">
        <button type="button" className="dev-small" disabled={s.allyGave || gift.flyAt !== null} onClick={() => (gift.force = true)}>
          dar la pila ahora
        </button>
      </div>
      <div className="dev-params">
        {ALLY_LABELS.map(([k, label]) => (
          <NumberField key={k} label={label} get={() => ALLY[k]} set={(v) => (ALLY[k] = v)} />
        ))}
        {GATE_LABELS.map(([k, label]) => (
          <NumberField key={k} label={label} get={() => GATE[k]} set={(v) => (GATE[k] = v)} />
        ))}
      </div>
    </div>
  )
}

const PACE_LABELS: [keyof typeof PACE, string][] = [
  ['sneakSpeed', 'guardia sigilo (m/s)'],
  ['walkSpeed', 'guardia caminar (m/s)'],
  ['runSpeed', 'guardia correr (m/s)'],
  ['pushMin', 'empuje para moverse (0–1)'],
  ['pushWalk', 'empuje para caminar (0–1)'],
  ['pushRun', 'empuje para correr (0–1)'],
  ['hysteresis', 'histéresis del empuje'],
]

function NumberField({ label, get, set }: { label: string; get: () => number; set: (v: number) => void }) {
  const [text, setText] = useState(String(get()))
  return (
    <label className="dev-field">
      <span>{label}</span>
      <input
        type="number"
        step="any"
        inputMode="decimal"
        value={text}
        onChange={(e) => {
          setText(e.target.value)
          const v = Number(e.target.value)
          if (e.target.value !== '' && Number.isFinite(v)) set(v)
        }}
      />
    </label>
  )
}

function ParamsTab() {
  return (
    <div className="dev-params">
      {PARAM_LABELS.map(([k, label]) => (
        <NumberField key={k} label={label} get={() => PARAMS[k]} set={(v) => (PARAMS[k] = v)} />
      ))}
      {PACE_LABELS.map(([k, label]) => (
        <NumberField key={k} label={label} get={() => PACE[k]} set={(v) => (PACE[k] = v)} />
      ))}
      {LIGHT_LABELS.map(([k, label]) => (
        <NumberField key={k} label={label} get={() => LIGHT[k]} set={(v) => (LIGHT[k] = v)} />
      ))}
      {BATTERY_LABELS.map(([k, label]) => (
        <NumberField key={k} label={label} get={() => BATTERY[k]} set={(v) => (BATTERY[k] = v)} />
      ))}
      {PACK_LABELS.map(([k, label]) => (
        <NumberField key={k} label={label} get={() => PACK[k]} set={(v) => (PACK[k] = v)} />
      ))}
      {NAMES.map((n) => (
        <NumberField
          key={n}
          label={`${n} cazando (m/s)`}
          get={() => CREATURES[n].speed}
          set={(v) => (CREATURES[n].speed = v)}
        />
      ))}
    </div>
  )
}

function LogTab() {
  return (
    <div className="dev-log">
      <button type="button" className="dev-small" onClick={clearLog}>
        Vaciar
      </button>
      <ol>
        {eventLog
          .slice()
          .reverse()
          .map((e, i) => (
            <li key={eventLog.length - i}>
              <time>{e.t.toFixed(1)} s</time> {e.text}
            </li>
          ))}
      </ol>
      {!eventLog.length && <p className="dev-empty">Sin eventos.</p>}
    </div>
  )
}

const fmtSound = (l: SoundLog | null) =>
  l
    ? `${l.label} · ${l.origin}${l.dist !== null ? ` · ${l.dist.toFixed(1)} m` : ''}${l.muffled ? ' · tras pared' : ''} · vol ${l.gain.toFixed(3)}`
    : '—'

const TEST_POS: [string, number, number][] = [
  ['izq. 4 m', -4, 0],
  ['der. 4 m', 4, 0],
  ['delante 12 m', 0, 12],
]

function SoundTab() {
  const [who, setWho] = useState<CreatureName>('conejo')
  const [pos, setPos] = useState(1)
  const settings = useSound.getState()
  const test = (id: SoundId) => {
    const [, side, ahead] = TEST_POS[pos]
    playSound(id, SOUNDS[id].positional ? { at: nearGuard(side, ahead), creature: who, origin: `prueba, ${who}` } : { origin: 'prueba' })
  }
  return (
    <div className="dev-sound">
      <dl>
        <dt>audio</dt>
        <dd>
          {contextState()} · {settings.muted ? 'silencio' : `${Math.round(settings.volume * 100)} %`}
        </dd>
        <dt>último</dt>
        <dd>
          {fmtSound(audioState.last)} {audioState.last && `(${audioState.last.at.toFixed(1)} s)`}
        </dd>
        <dt>pasos</dt>
        <dd>
          {guardNoise.pace} · {stepRate().toFixed(1)} /s · {guardNoise.speed.toFixed(2)} m/s
        </dd>
        <dt>pasos criaturas</dt>
        <dd>{audioState.creatureSteps}</dd>
      </dl>
      <ol className="dev-sound-recent">
        {audioState.recent.map((l, i) => (
          <li key={`${l.at}-${i}`}>
            <time>{l.at.toFixed(1)} s</time> {fmtSound(l)}
          </li>
        ))}
      </ol>
      <div className="dev-sound-row">
        {NAMES.map((n) => (
          <button key={n} type="button" className={`dev-small${who === n ? ' is-active' : ''}`} onClick={() => setWho(n)}>
            {n}
          </button>
        ))}
      </div>
      <div className="dev-sound-row">
        {TEST_POS.map(([label], i) => (
          <button key={label} type="button" className={`dev-small${pos === i ? ' is-active' : ''}`} onClick={() => setPos(i)}>
            {label}
          </button>
        ))}
      </div>
      <div className="dev-sound-grid">
        {(Object.keys(SOUNDS) as SoundId[]).map((id) => (
          <button key={id} type="button" className="dev-small" onClick={() => test(id)}>
            {SOUNDS[id].label}
            {SOUNDS[id].positional ? ' ◉' : ''}
          </button>
        ))}
      </div>
    </div>
  )
}

// ---- Endings (stage 20) ----------------------------------------------------------------------------------------
function ensurePlaying() {
  const s = useGame.getState()
  if (s.screen !== 'playing' || s.outcome !== null) s.start()
  useGame.setState({ phase: 'inside' })
}
function launchVictory(dance: boolean) {
  ensurePlaying()
  // From the doorway, wherever the guard is (the cinematic starts there).
  if (dance) startDance({ x: 0, z: 0.6 })
  else startVictory({ x: 0, z: 0.6 })
  useGame.setState({ hasKey: true, outcome: 'won', screen: 'gameover', hiddenIn: null })
}
function launchDefeat(n: CreatureName) {
  ensurePlaying()
  if (useGame.getState().hiddenIn !== null) useGame.setState({ hiddenIn: null })
  useGame.getState().caught(n)
}

function EndingsTab() {
  const phase = phaseNow()
  const music = musicPosition()
  const b = ending.kind === 'victoria' ? beatAt(ending.t) : null
  return (
    <div className="dev-allies">
      <dl>
        <dt>final</dt>
        <dd>{ending.kind ?? '—'}</dd>
        <dt>fase</dt>
        <dd className={phase ? 'dev-yes' : ''}>{phase ? `${phase} · ${PHASE_LABEL[phase]}` : '—'}</dd>
        <dt>tiempo de escena</dt>
        <dd>{ending.kind ? `${ending.t.toFixed(2)} s${ending.skipped ? ' (saltada)' : ''}` : '—'}</dd>
        <dt>reloj</dt>
        <dd>{ending.kind === 'victoria' && ending.musicFrom !== null ? `música (AudioContext) ${music?.toFixed(2) ?? '—'} s` : ending.kind ? 'render' : '—'}</dd>
        {b && b.beat >= 0 && (
          <>
            <dt>pulso</dt>
            <dd>
              {b.beat + 1} de 16 · fotograma {Math.floor((Math.max(0, ending.t - VICTORY.dance) % 8) * 30)}
            </dd>
          </>
        )}
        {ending.kind === 'derrota' && (
          <>
            <dt>atrapado por</dt>
            <dd>{ending.caughtBy}</dd>
            <dt>botones</dt>
            <dd>{ending.t >= DEFEAT.buttons ? 'visibles' : `a los ${DEFEAT.buttons} s`}</dd>
          </>
        )}
        <dt>movimiento reducido</dt>
        <dd>{ending.reduced ? 'sí' : 'no'}</dd>
      </dl>
      <div className="dev-sound-row">
        <button type="button" className="dev-small" onClick={() => launchVictory(false)}>
          victoria
        </button>
        <button type="button" className="dev-small" onClick={() => launchVictory(true)}>
          baile directo
        </button>
      </div>
      <div className="dev-sound-row">
        {NAMES.map((n) => (
          <button key={n} type="button" className="dev-small" onClick={() => launchDefeat(n)}>
            derrota: {n}
          </button>
        ))}
      </div>
    </div>
  )
}

export const DEV_TABS: DevTab[] = [
  { id: 'criaturas', label: 'Criaturas', render: () => <CreaturesTab /> },
  { id: 'guardia', label: 'Guardia', render: () => <GuardTab /> },
  { id: 'sonido', label: 'Sonido', render: () => <SoundTab /> },
  { id: 'luz', label: 'Luz', render: () => <LightTab /> },
  { id: 'manada', label: 'Manada', render: () => <PackTab /> },
  { id: 'aliados', label: 'Aliados', render: () => <AlliesTab /> },
  { id: 'finales', label: 'Finales', render: () => <EndingsTab /> },
  { id: 'parametros', label: 'Parámetros', render: () => <ParamsTab /> },
  { id: 'registro', label: 'Registro', render: () => <LogTab /> },
]
