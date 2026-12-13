// The landing page's 3D "price field" (React Three Fiber). Loaded lazily, only where WebGL works.
// A ploughed field before dawn: the front furrows are real weekly price series (time runs left to right, height is
// price relative to the series' own average), the furrows behind them are plain soil that fades into the horizon.
// Rendering is on demand: a frame is drawn only while something moves (the one-time rise, the pointer parallax).
import { Canvas, useFrame, useThree, type ThreeEvent } from '@react-three/fiber'
import { useEffect, useMemo, useRef, type RefObject } from 'react'
import * as THREE from 'three'
import type { FieldRow } from './fieldData'

export const ROW_PITCH = 1.45          // furrow spacing (world units)
export const FIELD_WIDTH = 12          // the two years of weekly prices span x = -6 .. 6
const ACROSS = 10                      // vertices across one furrow
const PLACEHOLDER_ROWS = 6
const SOIL_ROWS = 60

const SKY_FOG = '#0c1828'
const TROUGH = new THREE.Color('#0f1d30')
const CREST = new THREE.Color('#58789f')
const LINE = '#d3e1f3'
const LINE_HOT = '#ffffff'
const FORECAST = '#e2a64b'

export interface FieldSceneProps {
  rows: FieldRow[] | null
  weeks: number
  reducedMotion: boolean
  /** out of view: stop following the pointer */
  paused: boolean
  lowPower: boolean
  highlight: number | null
  labelRefs: RefObject<Array<HTMLElement | null>>
  onHover: (h: { row: number; week: number; x: number; y: number } | null) => void
}

/** Profile across a furrow: 0 at the edges, 1 on the crest (a soft, slightly pointed ridge). */
const profile = (u: number) => Math.pow((Math.cos(Math.PI * u) + 1) / 2, 0.85)

const xOfWeek = (i: number, weeks: number) => -FIELD_WIDTH / 2 + (i * FIELD_WIDTH) / Math.max(1, weeks - 1)

/** One mesh for all data furrows; a null week is flat soil (gaps are never filled in). */
function buildFieldGeometry(heights: Array<Array<number | null>>, weeks: number) {
  const nRows = heights.length
  const zSteps = nRows * ACROSS
  const pos = new Float32Array(weeks * (zSteps + 1) * 3)
  const col = new Float32Array(weeks * (zSteps + 1) * 3)
  const c = new THREE.Color()
  let k = 0
  for (let j = 0; j <= zSteps; j++) {
    const row = Math.min(nRows - 1, Math.floor(j / ACROSS))
    const u = (j - row * ACROSS) / ACROSS * 2 - 1                 // -1 .. 1 across the furrow
    const z = -(j / ACROSS) * ROW_PITCH + ROW_PITCH / 2
    const p = j === zSteps ? 0 : profile(u)
    for (let i = 0; i < weeks; i++) {
      const h = heights[row]?.[i] ?? 0
      const y = p * h
      pos[k] = xOfWeek(i, weeks); pos[k + 1] = y; pos[k + 2] = z
      c.copy(TROUGH).lerp(CREST, Math.min(1, p * (0.35 + h * 0.55)))
      col[k] = c.r; col[k + 1] = c.g; col[k + 2] = c.b
      k += 3
    }
  }
  const idx: number[] = []
  for (let j = 0; j < zSteps; j++) for (let i = 0; i < weeks - 1; i++) {
    const a = j * weeks + i, b = a + 1, d = a + weeks, e = d + 1
    idx.push(a, d, b, b, d, e)
  }
  const g = new THREE.BufferGeometry()
  g.setAttribute('position', new THREE.BufferAttribute(pos, 3))
  g.setAttribute('color', new THREE.BufferAttribute(col, 3))
  g.setIndex(idx)
  g.computeVertexNormals()
  return g
}

/** Plain soil all around: the same furrow pitch, low and uniform, so it can never be read as data. */
function buildSoilGeometry() {
  const zSteps = SOIL_ROWS * ACROSS
  const g = new THREE.PlaneGeometry(90, SOIL_ROWS * ROW_PITCH, 1, zSteps)
  g.rotateX(-Math.PI / 2)
  const pos = g.attributes.position as THREE.BufferAttribute
  const col = new Float32Array(pos.count * 3)
  const c = new THREE.Color()
  for (let v = 0; v < pos.count; v++) {
    const z = pos.getZ(v)
    const u = (((z / ROW_PITCH) % 1) + 1) % 1 * 2 - 1
    const y = profile(u) * 0.14 - 0.02
    pos.setY(v, y)
    c.copy(TROUGH).lerp(CREST, profile(u) * 0.22)
    col[v * 3] = c.r; col[v * 3 + 1] = c.g; col[v * 3 + 2] = c.b
  }
  g.setAttribute('color', new THREE.BufferAttribute(col, 3))
  g.translate(0, 0, -(SOIL_ROWS * ROW_PITCH) / 2 + ROW_PITCH * 4)
  g.computeVertexNormals()
  return g
}

function crestPositions(heights: Array<number | null>, z: number, weeks: number) {
  // pairs of points between consecutive observed weeks: a missing week breaks the line
  const seg: number[] = []
  for (let i = 0; i < weeks - 1; i++) {
    const a = heights[i], b = heights[i + 1]
    if (a == null || b == null) continue
    seg.push(xOfWeek(i, weeks), a + 0.012, z, xOfWeek(i + 1, weeks), b + 0.012, z)
  }
  return new Float32Array(seg)
}

function Crest({ heights, z, weeks, state }: { heights: Array<number | null>; z: number; weeks: number; state: 'hot' | 'dim' | 'normal' }) {
  const geom = useMemo(() => {
    const g = new THREE.BufferGeometry()
    g.setAttribute('position', new THREE.BufferAttribute(crestPositions(heights, z, weeks), 3))
    return g
  }, [heights, z, weeks])
  useEffect(() => () => geom.dispose(), [geom])
  return (
    <lineSegments geometry={geom}>
      <lineBasicMaterial color={state === 'hot' ? LINE_HOT : LINE} transparent opacity={state === 'hot' ? 1 : state === 'dim' ? 0.28 : 0.72} />
    </lineSegments>
  )
}

const DAY = 86_400_000
/** x of a calendar date on the week axis (forecast weeks may end on a different weekday than the price weeks). */
const xOfDate = (date: string, first: string, weeks: number) =>
  -FIELD_WIDTH / 2 + ((Date.parse(date) - Date.parse(first)) / (7 * DAY)) * (FIELD_WIDTH / Math.max(1, weeks - 1))

function ForecastTip({ row, z, weeks, dim }: { row: FieldRow; z: number; weeks: number; dim: boolean }) {
  const objs = useMemo(() => {
    let lastIdx = -1
    row.heights.forEach((h, i) => { if (h != null) lastIdx = i })
    if (lastIdx < 0 || !row.forecast.length || !row.dates[0]) return null
    const pts = [new THREE.Vector3(xOfWeek(lastIdx, weeks), (row.heights[lastIdx] ?? 0) + 0.012, z)]
    for (const f of [...row.forecast].sort((a, b) => a.horizon - b.horizon))
      pts.push(new THREE.Vector3(xOfDate(f.week, row.dates[0], weeks), f.height + 0.012, z))
    const line = new THREE.Line(
      new THREE.BufferGeometry().setFromPoints(pts),
      new THREE.LineDashedMaterial({ color: FORECAST, dashSize: 0.12, gapSize: 0.07, transparent: true }),
    )
    line.computeLineDistances()
    const dots = new THREE.InstancedMesh(
      new THREE.SphereGeometry(0.055, 12, 8),
      new THREE.MeshBasicMaterial({ color: FORECAST, transparent: true }),
      pts.length - 1,
    )
    pts.slice(1).forEach((p, i) => dots.setMatrixAt(i, new THREE.Matrix4().makeTranslation(p.x, p.y, p.z)))
    return { line, dots }
  }, [row, z, weeks])
  useEffect(() => () => {
    if (!objs) return
    objs.line.geometry.dispose(); (objs.line.material as THREE.Material).dispose()
    objs.dots.geometry.dispose(); (objs.dots.material as THREE.Material).dispose()
  }, [objs])
  if (!objs) return null
  const opacity = dim ? 0.35 : 1
  return <group><primitive object={objs.line} material-opacity={opacity} /><primitive object={objs.dots} material-opacity={opacity} /></group>
}

function Field({ rows, weeks, reducedMotion, paused, highlight, labelRefs, onHover }: Omit<FieldSceneProps, 'lowPower'>) {
  const invalidate = useThree((s) => s.invalidate)
  const camera = useThree((s) => s.camera)
  const size = useThree((s) => s.size)
  const group = useRef<THREE.Group>(null)
  const rise = useRef<{ start: number } | null>(null)
  const pointer = useRef({ x: 0, y: 0 })
  const tmp = useMemo(() => new THREE.Vector3(), [])
  const look = useMemo(() => new THREE.Vector3(), [])

  // Staging. The field is turned so the past recedes into the fog on the left and the present, with its forecast
  // tips, comes toward the viewer on the right. Phones turn it further so the newest weeks stay in frame.
  const narrow = size.width < 640 // matches the sm breakpoint where furrow names become a list
  const stage = narrow
    ? { yaw: -0.62, shift: -3.4, cam: [0, 8.5, 14.5], target: [-0.6, 0.9, -2.0] }
    : { yaw: -0.2, shift: -0.2, cam: [0.4, 6.6, 15.8], target: [0.5, 1.45, -2.8] }

  const heights = useMemo(
    () => (rows ? rows.map((r) => r.heights) : Array.from({ length: PLACEHOLDER_ROWS }, () => Array<number | null>(weeks).fill(0.16))),
    [rows, weeks],
  )
  const field = useMemo(() => buildFieldGeometry(heights, weeks), [heights, weeks])
  const soil = useMemo(() => buildSoilGeometry(), [])
  useEffect(() => () => field.dispose(), [field])
  useEffect(() => () => soil.dispose(), [soil])

  // the one orchestrated moment: when real prices arrive the furrows rise from flat soil, once
  const reducedRef = useRef(reducedMotion)
  useEffect(() => { reducedRef.current = reducedMotion }, [reducedMotion])
  useEffect(() => {
    if (!rows || !group.current) return
    if (reducedRef.current) { group.current.scale.y = 1; invalidate(); return }
    group.current.scale.y = 0.06
    rise.current = { start: performance.now() }
    invalidate()
  }, [rows, invalidate])

  // gentle parallax that follows the pointer (not with reduced motion, not when scrolled away)
  useEffect(() => {
    if (reducedMotion || paused) return
    const move = (e: PointerEvent) => {
      pointer.current = { x: (e.clientX / window.innerWidth) * 2 - 1, y: (e.clientY / window.innerHeight) * 2 - 1 }
      invalidate()
    }
    window.addEventListener('pointermove', move, { passive: true })
    return () => window.removeEventListener('pointermove', move)
  }, [reducedMotion, paused, invalidate])

  const labelWidth = useRef<number[]>([])
  const anchors = useMemo(() => (rows ?? []).map((r, i) => {
    const hs = heights[i] ?? []
    let li = -1
    for (let k = hs.length - 1; k >= 0; k--) if (hs[k] != null) { li = k; break }
    const lastX = xOfWeek(Math.max(li, 0), weeks), lastY = li >= 0 ? (hs[li] as number) : 0
    const fc = r.dates[0] ? [...r.forecast].sort((a, b) => b.horizon - a.horizon)[0] : undefined
    return fc ? { lastX, lastY, endX: xOfDate(fc.week, r.dates[0], weeks), endY: fc.height } : { lastX, lastY, endX: lastX, endY: lastY }
  }), [rows, heights, weeks])

  useFrame(() => {
    let moving = false
    if (rise.current && group.current) {
      const t = Math.min(1, (performance.now() - rise.current.start) / 1500)
      group.current.scale.y = 0.06 + 0.94 * (1 - Math.pow(1 - t, 3))
      if (t < 1) moving = true; else rise.current = null
    }
    const [cx, cy, cz] = stage.cam
    const goal = tmp.set(cx + pointer.current.x * 0.6, cy - pointer.current.y * 0.3, cz)
    if (camera.position.distanceTo(goal) > 0.002) {
      camera.position.lerp(goal, reducedMotion ? 1 : 0.08)
      moving = true
    }
    camera.lookAt(look.set(stage.target[0], stage.target[1], stage.target[2]))
    camera.updateMatrixWorld()
    // pin each furrow's HTML label just past the end of its line (the last forecast dot, else the newest week), then
    // lay the labels out: at least LABEL_GAP px apart, flipped to the left of the line's end near the right edge,
    // and kept inside the field so none is cut off
    const g = group.current
    const els = labelRefs.current
    if (g && els?.length) {
      g.updateWorldMatrix(true, false)
      const W = size.width, H = size.height
      const pos: Array<{ i: number; x: number; y: number; xStart: number; w: number; on: boolean }> = []
      els.forEach((el, i) => {
        if (!el) return
        const a = anchors[i]
        if (!a) return
        tmp.set(a.endX, a.endY * g.scale.y + 0.05, -i * ROW_PITCH)
        g.localToWorld(tmp).project(camera)
        const x = (tmp.x * 0.5 + 0.5) * W, y = (-tmp.y * 0.5 + 0.5) * H, on = tmp.z < 1
        tmp.set(a.lastX, a.lastY * g.scale.y + 0.05, -i * ROW_PITCH)
        g.localToWorld(tmp).project(camera)
        // label widths never change, so measure each once (no layout read in later frames)
        const w = labelWidth.current[i] || (labelWidth.current[i] = el.offsetWidth)
        pos.push({ i, x: x + 6, y, xStart: (tmp.x * 0.5 + 0.5) * W, w, on })
      })
      for (const p of pos) if (p.x + p.w > W - 12) p.x = Math.max(8, p.xStart - p.w - 8)   // flip left of the line's end
      pos.sort((a, b) => b.y - a.y)                                    // front (lowest on screen) first
      for (let k = 1; k < pos.length; k++) pos[k].y = Math.min(pos[k].y, pos[k - 1].y - LABEL_GAP)
      // if the stack ran off the top, slide it all down, keeping the gaps
      const top = pos.length ? pos[pos.length - 1].y : 0
      if (top < 12) for (const p of pos) p.y += 12 - top
      for (const p of pos) placeLabel(els[p.i], p.x, Math.min(p.y, H - 12), p.on && p.x >= 0 && p.x + p.w <= W)
    }
    if (moving) invalidate()
  })

  const onMove = (e: ThreeEvent<PointerEvent>) => {
    if (!rows) return
    const p = e.object.worldToLocal(e.point.clone())
    const row = Math.round(-p.z / ROW_PITCH)
    const week = Math.round(((p.x + FIELD_WIDTH / 2) / FIELD_WIDTH) * (weeks - 1))
    if (row < 0 || row >= rows.length || week < 0 || week >= weeks) { onHover(null); return }
    onHover({ row, week, x: e.nativeEvent.offsetX, y: e.nativeEvent.offsetY })
  }

  return (
    <>
      <hemisphereLight args={['#6d88b0', '#0b1626', 0.75]} />
      <directionalLight position={[-5, 9, 8]} intensity={1.25} color="#c4d6ef" />
      {/* the first light of the day, low on the horizon behind the field */}
      <directionalLight position={[5, 1.6, -14]} intensity={1.5} color="#f4e2c0" />
      <group rotation-y={stage.yaw} position-x={stage.shift}>
        <mesh geometry={soil}>
          <meshStandardMaterial vertexColors roughness={1} metalness={0} flatShading />
        </mesh>
        <group ref={group} scale={[1, rows ? 0.06 : 1, 1]}>
          <mesh geometry={field} onPointerMove={onMove} onPointerOut={() => onHover(null)}>
            <meshStandardMaterial vertexColors roughness={0.92} metalness={0} flatShading />
          </mesh>
          {rows?.map((r, i) => (
            <group key={r.id}>
              <Crest heights={r.heights} z={-i * ROW_PITCH} weeks={weeks} state={highlight == null ? 'normal' : highlight === i ? 'hot' : 'dim'} />
              <ForecastTip row={r} z={-i * ROW_PITCH} weeks={weeks} dim={highlight != null && highlight !== i} />
            </group>
          ))}
        </group>
      </group>
    </>
  )
}

const LABEL_GAP = 20   // px between furrow labels, centre to centre (13 px text)

/** Positions an HTML furrow label over the canvas (DOM write from the render loop, outside React state). */
function placeLabel(el: HTMLElement | null, x: number, y: number, visible: boolean) {
  if (!el) return
  el.style.transform = `translate(${x.toFixed(1)}px, ${y.toFixed(1)}px) translate(0, -50%)`
  el.style.opacity = visible ? '' : '0'
}

export default function FieldScene(props: FieldSceneProps) {
  return (
    <Canvas
      frameloop="demand"
      dpr={props.lowPower ? [1, 1.25] : [1, 1.75]}
      gl={{ antialias: !props.lowPower, alpha: true, powerPreference: props.lowPower ? 'low-power' : 'high-performance' }}
      camera={{ fov: 32, near: 0.1, far: 90, position: [0.4, 6.6, 15.8] }}
      onCreated={({ scene }) => { scene.fog = new THREE.Fog(SKY_FOG, 14, 46) }}
      aria-hidden
    >
      <Field {...props} />
    </Canvas>
  )
}
