// The app's light 3D accent: a sheet of pink and white points rolling slowly behind the page title band.
// Decoration only (no data), so it stays quiet: one canvas for the whole app (it lives in the layout and survives page
// changes), ~30 frames a second, paused while the band is off screen or the tab is hidden. The layout loads it lazily
// and only on wide screens with motion allowed and a capable device; the still-frame checks below are a second guard.
import { useEffect, useRef } from 'react'
import * as THREE from 'three'

const COLS = 96
const ROWS = 28
const PINK = new THREE.Color('#ff3d8b')
const WHITE = new THREE.Color('#ffffff')

function lowPower(): boolean {
  const n = navigator as Navigator & { deviceMemory?: number }
  return (n.hardwareConcurrency ?? 8) <= 4 || (n.deviceMemory ?? 8) <= 4
}

export default function AmbientWave() {
  const host = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const el = host.current
    if (!el) return
    const still = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches || lowPower()

    let renderer: THREE.WebGLRenderer
    try {
      renderer = new THREE.WebGLRenderer({ antialias: false, alpha: true, powerPreference: 'low-power' })
    } catch {
      return                                                    // no WebGL: the navy band alone is fine
    }
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 1.5))
    renderer.setClearColor(0x000000, 0)
    el.appendChild(renderer.domElement)

    const scene = new THREE.Scene()
    const camera = new THREE.PerspectiveCamera(38, 1, 0.1, 100)
    camera.position.set(0, 3.2, 9)
    camera.lookAt(0, 0, -1)

    const n = COLS * ROWS
    const pos = new Float32Array(n * 3)
    const col = new Float32Array(n * 3)
    for (let r = 0; r < ROWS; r++) for (let c = 0; c < COLS; c++) {
      const i = (r * COLS + c) * 3
      pos[i] = (c / (COLS - 1) - 0.5) * 22
      pos[i + 2] = -(r / (ROWS - 1)) * 12 + 2
    }
    const geom = new THREE.BufferGeometry()
    geom.setAttribute('position', new THREE.BufferAttribute(pos, 3))
    geom.setAttribute('color', new THREE.BufferAttribute(col, 3))
    const mat = new THREE.PointsMaterial({ size: 0.075, vertexColors: true, transparent: true, opacity: 0.9,
      blending: THREE.AdditiveBlending, depthWrite: false, sizeAttenuation: true })
    const points = new THREE.Points(geom, mat)
    scene.add(points)

    const tmp = new THREE.Color()
    const shape = (t: number) => {
      for (let r = 0; r < ROWS; r++) for (let c = 0; c < COLS; c++) {
        const i = (r * COLS + c) * 3
        const x = pos[i], z = pos[i + 2]
        const y = Math.sin(x * 0.45 + t * 0.6) * 0.45 + Math.sin(z * 0.7 + x * 0.15 + t * 0.4) * 0.35
        pos[i + 1] = y
        // crests glow pink, troughs fade to dim white; far rows fade out
        const k = Math.min(1, Math.max(0, (y + 0.8) / 1.6))
        const fade = 0.25 + 0.75 * (1 - r / ROWS)
        tmp.copy(WHITE).lerp(PINK, k).multiplyScalar(fade * (0.35 + 0.65 * k))
        col[i] = tmp.r; col[i + 1] = tmp.g; col[i + 2] = tmp.b
      }
      geom.attributes.position.needsUpdate = true
      geom.attributes.color.needsUpdate = true
    }

    const resize = () => {
      const w = el.clientWidth, h = el.clientHeight
      if (!w || !h) return
      renderer.setSize(w, h, false)
      renderer.domElement.style.width = '100%'
      renderer.domElement.style.height = '100%'
      camera.aspect = w / h
      camera.updateProjectionMatrix()
      renderer.render(scene, camera)
    }
    const ro = new ResizeObserver(resize)
    ro.observe(el)

    let visible = true
    const io = new IntersectionObserver(([e]) => { visible = e.isIntersecting })
    io.observe(el)

    shape(1.2)
    resize()
    let raf = 0, last = 0, t = 1.2
    const loop = (now: number) => {
      raf = requestAnimationFrame(loop)
      if (!visible || document.hidden || now - last < 33) return   // ~30 fps, nothing while unseen
      t += Math.min(now - last, 100) / 1000
      last = now
      shape(t)
      renderer.render(scene, camera)
    }
    if (!still) raf = requestAnimationFrame(loop)

    return () => {
      cancelAnimationFrame(raf)
      ro.disconnect(); io.disconnect()
      geom.dispose(); mat.dispose(); renderer.dispose()
      renderer.domElement.remove()
    }
  }, [])

  return <div ref={host} aria-hidden className="absolute inset-0" />
}
