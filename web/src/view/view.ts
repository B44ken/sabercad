// draws scenes with three.js, and lets one look around
import {
  BufferAttribute, BufferGeometry, Color, DirectionalLight, DoubleSide, FrontSide, Group, HemisphereLight, LineBasicMaterial, LineSegments,
  type Material, Matrix4, Mesh, MeshBasicMaterial, MeshStandardMaterial, PerspectiveCamera, Points, PointsMaterial, Scene as Stage, Vector2, Vector3,
  WebGLRenderer,
} from 'three'
import { LineMaterial } from 'three/addons/lines/LineMaterial.js'
import { LineSegments2 } from 'three/addons/lines/LineSegments2.js'
import { LineSegmentsGeometry } from 'three/addons/lines/LineSegmentsGeometry.js'
import type { Pose, V3 } from './matrix'
import type { Picture, Skin } from './picture'
import type { Item, Tone, Warp } from './scene'

/** what the camera looks at: how far things go from there to the side and up, whichever way they are turned around z */
export interface Frame { at: V3; wide: number; high: number }

const TONES: Record<'light' | 'dark', Record<Tone | 'line', number>> = {
  light: { part: 0x6f9fd8, rest: 0x9b9b9b, tool: 0xe0524f, guide: 0x6b6b6b, line: 0x1d2a3a },
  dark: { part: 0x6c9ddb, rest: 0xa8a8a8, tool: 0xe8605c, guide: 0xb5b5b5, line: 0x0b1118 },
}
const YAW = -0.5, PITCH = 0.45
const WAYS = { none: 0, from: 1, along: 2, around: 3, twist: 4 }

/** a warp happens on the graphics card, for faces and edges alike */
function warped<M extends Material>(material: M) {
  const uniforms = { way: { value: 0 }, much: { value: new Vector3() } }
  material.onBeforeCompile = shader => {
    Object.assign(shader.uniforms, uniforms)
    const vertex = `uniform int way; uniform vec3 much; attribute vec3 origin; attribute float along; varying float vAlong; varying float vMoved; varying vec3 vPlace;\n`
    shader.vertexShader = vertex + shader.vertexShader
      .replace('#include <beginnormal_vertex>', `#include <beginnormal_vertex>
        if (way == 4) { float a = much.x * (position.z - much.y) / much.z; objectNormal.xy = mat2(cos(a), sin(a), -sin(a), cos(a)) * objectNormal.xy; }`)
      .replace('#include <begin_vertex>', `#include <begin_vertex>
        if (way == 1) transformed = mix(origin, position, much.x);
        if (way == 4) { float a = much.x * (position.z - much.y) / much.z; transformed.xy = mat2(cos(a), sin(a), -sin(a), cos(a)) * position.xy; }
        vAlong = along; vMoved = way == 1 ? distance(origin, position) : 0.; vPlace = transformed;`)
    shader.fragmentShader = `uniform int way; uniform vec3 much; varying float vAlong; varying float vMoved; varying vec3 vPlace;\n` + shader.fragmentShader
      .replace('#include <clipping_planes_fragment>', `#include <clipping_planes_fragment>
        if (way == 2 && vAlong > much.x) discard;
        if (way == 3) { float a = atan(vPlace.y, vPlace.x); if (a < -1e-4) a += 6.2831853; if (a > much.x) discard; }`)
      .replace('#include <color_fragment>', `#include <color_fragment>
        if (way == 1) diffuseColor.rgb = mix(diffuseColor.rgb, vec3(0.75, 0.09, 0.08), much.y * smoothstep(0.002, 0.03, vMoved / much.z));`)
  }
  return Object.assign(material, { warp: uniforms })
}

/** one picture on the stage */
class Body {
  readonly group = new Group()
  private skins: { mesh: Mesh; before: Mesh; material: ReturnType<typeof warped<MeshStandardMaterial>>; first: ReturnType<typeof warped<MeshBasicMaterial>>; flat: boolean }[] = []
  private edges?: LineSegments<BufferGeometry, ReturnType<typeof warped<LineBasicMaterial>>>
  private lines?: LineSegments2
  private dots?: Points<BufferGeometry, PointsMaterial>
  private warp?: Float32Array
  private size: number

  constructor(readonly picture: Picture, readonly guide: boolean) {
    this.group.matrixAutoUpdate = false
    this.size = 0.1 * Math.max(...picture.high.map((x, i) => x - picture.low[i])) || 1
    for (const [skin, flat] of [[picture.solid, false], [picture.flat, true]] as const) if (skin) this.addSkin(skin, flat)
    if (picture.edges.length) {
      this.edges = new LineSegments(geometry(picture.edges), warped(new LineBasicMaterial({ transparent: true })))
      this.group.add(this.edges)
    }
    const rows = [...picture.curves, ...picture.rings]
    if (rows.length) {
      const pairs: number[] = []
      for (const row of rows) for (let i = 3; i < row.length; i += 3) pairs.push(...row.subarray(i - 3, i + 3))
      this.lines = new LineSegments2(new LineSegmentsGeometry().setPositions(pairs), new LineMaterial({ linewidth: picture.curves.length && !guide ? 2.6 : 1.6, transparent: true }))
      this.group.add(this.lines)
    }
    if (picture.points.length) {
      const material = new PointsMaterial({ size: 9, sizeAttenuation: false, transparent: true })
      material.onBeforeCompile = shader => {
        shader.fragmentShader = shader.fragmentShader.replace('#include <clipping_planes_fragment>', '#include <clipping_planes_fragment>\nif (length(gl_PointCoord - 0.5) > 0.5) discard;')
      }
      this.dots = new Points(geometry(picture.points), material)
      this.group.add(this.dots)
    }
    this.group.traverse(one => { one.frustumCulled = false })
  }

  private addSkin({ corners, normals }: Skin, flat: boolean) {
    const shape = geometry(corners)
    shape.setAttribute('normal', new BufferAttribute(normals, 3))
    const behind = { polygonOffset: true, polygonOffsetFactor: flat ? 0.5 : 1, polygonOffsetUnits: flat ? 0.5 : 1, side: flat ? DoubleSide : FrontSide }
    const material = warped(new MeshStandardMaterial({ roughness: 0.62, metalness: 0, ...behind }))
    // something half seen first covers what lies behind it, so that only its front shows through
    const first = warped(new MeshBasicMaterial({ colorWrite: false, transparent: true, ...behind }))
    const one = { mesh: new Mesh(shape, material), before: new Mesh(shape, first), material, first, flat }
    this.skins.push(one)
    this.group.add(one.before, one.mesh)
  }

  show(item: Item, color: (tone: Tone | 'line') => Color, order: number) {
    const { x, y, z, at } = item.pose
    this.group.matrix.set(x[0], y[0], z[0], at[0], x[1], y[1], z[1], at[1], x[2], y[2], z[2], at[2], 0, 0, 0, 1)
    this.group.matrixWorldNeedsUpdate = true
    const paint = color(item.tone).clone()
    if (item.from) paint.lerpColors(color(item.from.tone), paint, item.from.t)
    this.setWarp(item.warp)
    for (const { mesh, before, material, first, flat } of this.skins) {
      const seen = item.seen * (flat ? 0.9 * (item.filled ?? 1) : 1), solid = seen > 0.995
      mesh.visible = seen > 0.004 && !item.hollow
      before.visible = mesh.visible && !solid && !flat
      if (material.transparent === solid) { material.transparent = !solid; material.needsUpdate = true }
      material.opacity = seen
      material.depthWrite = solid
      material.color.copy(paint)
      before.renderOrder = order
      mesh.renderOrder = order + 0.2
      for (const one of [material, first]) this.pass(one, item.warp)
    }
    if (this.edges) {
      const seen = item.seen * (item.edges ?? 1)
      this.edges.visible = seen > 0.01
      this.edges.renderOrder = order + 0.4
      this.edges.material.opacity = 0.55 * seen
      this.edges.material.color.copy(color('line'))
      this.pass(this.edges.material, item.warp)
    }
    if (this.lines) {
      const count = this.lines.geometry.getAttribute('instanceStart').count, drawn = Math.round(count * (item.drawn ?? 1))
      this.lines.visible = drawn > 0 && item.seen > 0.01
      this.lines.geometry.instanceCount = drawn
      this.lines.renderOrder = order + 0.5
      this.lines.material.opacity = (this.guide ? item.seen : Math.min(1, item.seen * 1.5)) * (this.picture.rings.length ? item.edges ?? 1 : 1)
      this.lines.material.color.copy(paint)
      if (this.picture.rings.length) this.lines.material.color.lerp(color('line'), 0.45)
    }
    if (this.dots) {
      this.dots.geometry.setDrawRange(0, Math.ceil(this.picture.points.length / 3 * (item.drawn ?? 1)))
      this.dots.renderOrder = order + 0.6
      this.dots.material.opacity = item.seen
      this.dots.material.color.copy(paint)
    }
  }

  /** where each corner comes from, or how far along it is */
  private setWarp(warp?: Warp) {
    if (!warp || !('corners' in warp) || this.warp === warp.corners) return
    this.warp = warp.corners
    const name = warp.kind === 'from' ? 'origin' : 'along', size = warp.kind === 'from' ? 3 : 1
    this.skins[0]?.mesh.geometry.setAttribute(name, new BufferAttribute(warp.corners, size))
    this.edges?.geometry.setAttribute(name, new BufferAttribute(warp.edges, size))
  }
  private pass({ warp: { way, much } }: { warp: { way: { value: number }; much: { value: Vector3 } } }, warp?: Warp) {
    way.value = WAYS[warp?.kind ?? 'none']
    if (warp?.kind === 'twist') much.value.set(warp.angle * Math.PI / 180, warp.low, warp.high - warp.low || 1)
    else if (warp) much.value.set(warp.t, 'glow' in warp ? 0.9 * (warp.glow ?? 0) : 0, this.size)
  }

  dispose() {
    this.group.traverse(one => {
      if (one instanceof Mesh || one instanceof LineSegments || one instanceof Points) { one.geometry.dispose(); (one.material as Material).dispose() }
    })
  }
}

function geometry(corners: Float32Array) {
  return new BufferGeometry().setAttribute('position', new BufferAttribute(corners, 3))
}

export class View {
  private stage = new Stage()
  private camera = new PerspectiveCamera(28, 1, 0.1, 1000)
  private renderer: WebGLRenderer
  private light = new Group()
  private bodies = new Map<string, Body>()
  private dark = matchMedia('(prefers-color-scheme: dark)')
  private frame: Frame = { at: [0, 0, 0], wide: 50, high: 50 }
  private yaw = YAW
  private pitch = PITCH
  private zoom = 1
  private shift = new Vector3()
  private asked = 0
  /** called after every picture, with where a point in space lies on the canvas */
  drawn?: (place: (p: V3) => [number, number]) => void

  constructor(private canvas: HTMLCanvasElement) {
    this.renderer = new WebGLRenderer({ canvas, antialias: true, alpha: true })
    this.renderer.sortObjects = true
    this.camera.up.set(0, 0, 1)
    const key = new DirectionalLight(0xffffff, 1.25), fill = new DirectionalLight(0xffffff, 0.45)
    key.position.set(-0.7, 1.1, 1)
    fill.position.set(1.2, -0.2, 0.6)
    this.light.add(key, fill, key.target, fill.target)
    this.stage.add(new HemisphereLight(0xffffff, 0xb4b6c0, 2.1), this.light)
    this.lookAround()
    new ResizeObserver(() => this.ask()).observe(canvas)
    this.dark.addEventListener('change', () => { this.paint = undefined; this.show(this.items) })
  }

  private items: Item[] = []
  private paint?: Record<string, Color>
  private color = (tone: Tone | 'line') => {
    this.paint ??= Object.fromEntries(Object.entries(TONES[this.dark.matches ? 'dark' : 'light']).map(([name, hex]) => [name, new Color(hex)]))
    return this.paint[tone]
  }

  /** all of the frame is seen. Nothing else but the user moves the camera. anew: also from the usual side, or more from the
   *  left if the model is longer that way */
  fit(frame: Frame, anew: boolean, long = false) {
    this.frame = frame
    this.zoom = 1
    this.shift.set(0, 0, 0)
    if (anew) { this.yaw = long ? YAW - 0.57 : YAW; this.pitch = PITCH }
    this.ask()
  }
  /** where the camera is, for tests */
  get matrix() { return [...this.camera.matrixWorld.elements, ...this.camera.projectionMatrix.elements] }

  show(items: Item[]) {
    this.items = items
    const left = new Set(this.bodies.keys())
    // half seen things go from back to front, by where they begin, so that what is inside comes before what is around it
    const near = ({ picture: { low, high }, pose, tone, below }: Item) => {
      if (below) return Infinity
      const [a, b] = [new Vector3(...low), new Vector3(...high)], place = matrix(pose)
      return a.clone().add(b).multiplyScalar(0.5).applyMatrix4(place).distanceTo(this.camera.position) - a.distanceTo(b) / 2 * (tone === 'part' ? 1.001 : 1)
    }
    const order = new Map(items.map(item => [item, near(item)] as const).sort((a, b) => b[1] - a[1]).map(([item], i) => [item, i + 1]))
    for (const item of items) {
      let body = this.bodies.get(item.key)
      if (body && body.picture !== item.picture) { this.remove(item.key); body = undefined }
      if (!body) {
        body = new Body(item.picture, item.tone === 'guide')
        this.bodies.set(item.key, body)
        this.stage.add(body.group)
      }
      left.delete(item.key)
      body.show(item, this.color, item.seen > 0.995 ? 0 : order.get(item)!)
    }
    for (const key of left) this.remove(key)
    this.ask()
  }
  private remove(key: string) {
    const body = this.bodies.get(key)!
    this.stage.remove(body.group)
    body.dispose()
    this.bodies.delete(key)
  }

  private ask() { this.asked ||= requestAnimationFrame(() => { this.asked = 0; this.render() }) }

  private render() {
    const { clientWidth: width, clientHeight: height } = this.canvas
    if (!width || !height) return
    const ratio = Math.min(devicePixelRatio || 1, 2), size = this.renderer.getSize(new Vector2())
    if (size.x !== width || size.y !== height || this.renderer.getPixelRatio() !== ratio) {
      this.renderer.setPixelRatio(ratio)
      this.renderer.setSize(width, height, false)
    }
    const { camera } = this
    camera.aspect = width / height
    const { wide, high } = this.frame, all = wide + high
    const half = Math.tan(camera.fov / 2 * Math.PI / 180), [s, c] = [Math.sin(PITCH), Math.cos(PITCH)]  // not of the way it looks now, or turning would change the distance
    const away = (Math.max((high * c + wide * s) / half, wide / half / camera.aspect) * 1.06 + wide * c + high * s) / this.zoom
    const at = new Vector3(...this.frame.at).add(this.shift.clone().multiplyScalar(all))
    camera.position.set(Math.sin(this.yaw) * Math.cos(this.pitch), -Math.cos(this.yaw) * Math.cos(this.pitch), Math.sin(this.pitch)).multiplyScalar(away).add(at)
    camera.near = Math.max(away - all * 8, away * 0.02)
    camera.far = away + all * 12
    camera.lookAt(at)
    camera.updateProjectionMatrix()
    camera.updateMatrixWorld()
    this.light.quaternion.copy(camera.quaternion)
    this.renderer.render(this.stage, camera)
    this.drawn?.(p => {
      const q = new Vector3(...p).project(camera)
      return [(q.x + 1) / 2 * width, (1 - q.y) / 2 * height]
    })
  }

  /** drag turns, two fingers or the right button move, the wheel or a pinch comes closer */
  private lookAround() {
    const { canvas } = this, held = new Map<number, [number, number]>()
    const move = (dx: number, dy: number) => {
      const right = new Vector3().setFromMatrixColumn(this.camera.matrixWorld, 0), up = new Vector3().setFromMatrixColumn(this.camera.matrixWorld, 1)
      const size = 2.2 / canvas.clientHeight / this.zoom
      this.shift.addScaledVector(right, -dx * size).addScaledVector(up, dy * size)
      this.ask()
    }
    const spread = () => { const [a, b] = [...held.values()]; return Math.hypot(a[0] - b[0], a[1] - b[1]) || 1 }
    const closer = (by: number) => { this.zoom = Math.min(20, Math.max(0.3, this.zoom * by)); this.ask() }
    canvas.onpointerdown = event => { held.set(event.pointerId, [event.clientX, event.clientY]); canvas.setPointerCapture(event.pointerId) }
    canvas.onpointermove = event => {
      const old = held.get(event.pointerId)
      if (!old) return
      const [dx, dy] = [event.clientX - old[0], event.clientY - old[1]], before = held.size > 1 ? spread() : 0
      held.set(event.pointerId, [event.clientX, event.clientY])
      if (held.size > 1) { move(dx / held.size, dy / held.size); closer(spread() / before) }
      else if (event.buttons & 6 || event.shiftKey) move(dx, dy)
      else this.turn(-dx * 0.009, dy * 0.009)
    }
    canvas.onpointerup = canvas.onpointercancel = event => { held.delete(event.pointerId) }
    canvas.oncontextmenu = event => event.preventDefault()
    canvas.addEventListener('wheel', event => { event.preventDefault(); closer(Math.exp(-event.deltaY * (event.ctrlKey ? 0.01 : 0.0015))) }, { passive: false })
  }
  turn(yaw: number, pitch: number) {
    this.yaw += yaw
    this.pitch = Math.max(-1.5, Math.min(1.5, this.pitch + pitch))
    this.ask()
  }
}

const matrix = ({ x, y, z, at }: Pose) => new Matrix4().set(x[0], y[0], z[0], at[0], x[1], y[1], z[1], at[1], x[2], y[2], z[2], at[2], 0, 0, 0, 1)
