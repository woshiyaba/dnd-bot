import { useEffect, useRef } from 'react'
import type { Position, World } from '../types/game'
import { floor, furniture, person, treasure, TILE } from '../game/tavern'

const clamp = (n: number, min: number, max: number) =>
  max <= min ? (min + max) / 2 : Math.max(min, Math.min(max, n))
const same = (a: Position, b: Position | null) => !!b && a.x === b.x && a.y === b.y

export function Board({
  world,
  selected,
  onSelect,
}: {
  world: World
  selected: string
  onSelect: (id: string) => void
}) {
  const canvas = useRef<HTMLCanvasElement>(null)
  const camera = useRef({ x: 0, y: 0, size: 1 })
  const hover = useRef<Position | null>(null)
  const data = useRef({ world, selected })
  data.current = { world, selected }

  function cell(event: React.MouseEvent): Position {
    const { x, y, size } = camera.current
    const bounds = event.currentTarget.getBoundingClientRect()
    return {
      x: Math.floor((event.clientX - bounds.left - x) / size),
      y: Math.floor((event.clientY - bounds.top - y) / size),
    }
  }

  function onClick(event: React.MouseEvent) {
    const pos = cell(event)
    const candidates = [...world.items, ...world.actors, ...world.map.props].filter((obj) =>
      same(obj, pos),
    )
    const next = candidates.findIndex((obj) => obj.id === selected) + 1
    onSelect(candidates.length ? candidates[next % candidates.length].id : '')
  }

  useEffect(() => {
    const target = canvas.current!
    const ctx = target.getContext('2d')!
    const base = floor(data.current.world.map.tiles)
    const positions = new Map<string, Position>()
    let frame: number
    let then = 0

    function draw(now: number) {
      frame = requestAnimationFrame(draw)
      if (now - then < 16) return
      const dt = now - then
      then = now
      const { world: w, selected: id } = data.current
      const { clientWidth: width, clientHeight: height } = target
      if (!width || !height) return
      const ratio = window.devicePixelRatio
      if (target.width !== Math.round(width * ratio) || target.height !== Math.round(height * ratio)) {
        target.width = Math.round(width * ratio)
        target.height = Math.round(height * ratio)
      }
      ctx.setTransform(ratio, 0, 0, ratio, 0, 0)
      ctx.imageSmoothingEnabled = false
      ctx.fillStyle = '#0d111c'
      ctx.fillRect(0, 0, width, height)
      const size = clamp(Math.round(Math.max(height / 14, width / 20)), 38, 80)
      const zoom = size / TILE
      const all = [...w.map.props, ...w.actors, ...w.items]
      const hovered = all.findLast((o) => same(o, hover.current))
      const selected = all.find((o) => o.id === id)
      target.style.cursor = hovered ? 'pointer' : 'default'

      for (const key of positions.keys()) {
        if (!w.actors.some((a) => a.id === key)) positions.delete(key)
      }
      for (const a of w.actors) {
        const pos = positions.get(a.id) ?? { x: a.x, y: a.y }
        const amount = dt / 142
        for (const d of ['x', 'y'] as const) pos[d] += clamp(a[d] - pos[d], -amount, amount)
        positions.set(a.id, pos)
      }
      const me = positions.get(w.actor_id)
      const originX = Math.round(
        clamp(width / 2 - ((me?.x ?? 8) + 0.5) * size, width - base.width * zoom, 0),
      )
      const originY = Math.round(
        clamp(height / 2 - ((me?.y ?? 7) + 0.5) * size, height - base.height * zoom, 0),
      )
      camera.current = { x: originX, y: originY, size }

      ctx.save()
      ctx.translate(originX, originY)
      ctx.scale(zoom, zoom)
      ctx.drawImage(base, 0, 0)
      const visible = new Set(w.map.visible.map(([x, y]) => y * base.width + x))
      for (let y = 0; y < w.map.tiles.length; y++)
        for (let x = 0; x < w.map.tiles[y].length; x++) {
          if (!visible.has(y * base.width + x)) {
            ctx.fillStyle = '#090e20de'
            ctx.fillRect(x * TILE, y * TILE, TILE, TILE)
          } else if (w.combat && w.map.tiles[y][x] === '.') {
            ctx.lineWidth = 1 / zoom
            ctx.strokeStyle = '#f7b97042'
            ctx.strokeRect(x * TILE, y * TILE, TILE, TILE)
          }
        }
      for (const p of w.map.props) furniture(ctx, p, now)
      for (const item of w.items) treasure(ctx, item, (item.x + 0.5) * TILE, item.y * TILE + 13, now)
      for (const a of w.actors) {
        const pos = positions.get(a.id)!
        ctx.save()
        ctx.translate(Math.round(pos.x * TILE), Math.round(pos.y * TILE))
        person(ctx, a, a.id === w.actor_id, now, !same(a, pos))
        ctx.restore()
      }
      ctx.restore()
      ctx.save()
      ctx.translate(originX, originY)
      for (const obj of [hovered, selected]) {
        if (!obj) continue
        ctx.lineWidth = 2
        ctx.strokeStyle = obj === selected ? '#ffce79' : '#fff6d3a1'
        ctx.strokeRect(obj.x * size + 2, obj.y * size + 2, size - 4, size - 4)
      }
      const font = clamp(size * 0.23, 11, 15)
      ctx.font = '600 ' + font + 'px system-ui'
      ctx.textAlign = 'center'
      function label(name: string, x: number, y: number, color: string) {
        const span = ctx.measureText(name).width + 10
        ctx.fillStyle = '#140f1bd9'
        ctx.fillRect(x - span / 2, y - font, span, font + 6)
        ctx.fillStyle = color
        ctx.fillText(name, x, y + 1)
      }
      for (const a of w.actors) {
        const pos = positions.get(a.id)!
        const x = (pos.x + 0.5) * size,
          y = pos.y * size
        const mine = a.id === w.actor_id
        const name = a.name.length > 4 ? a.name.slice(0, 3) + '…' : a.name
        const tag = a.hp === 0 ? '倒下' : mine ? '你' : name
        label(tag, x, y + size + 2, mine ? '#fce186' : a.kind === 'npc' ? '#fff5e6' : '#99e9d5')
        if (w.combat) {
          ctx.fillStyle = '#241626'
          ctx.fillRect(x - size * 0.4, y - 7, size * 0.8, 5)
          ctx.fillStyle = w.combat.current === a.id ? '#ffcb53' : '#ec7067'
          ctx.fillRect(x - size * 0.4, y - 7, (size * 0.8 * a.hp) / a.max_hp, 5)
        }
      }
      if (hovered) label(hovered.name, (hovered.x + 0.5) * size, hovered.y * size - 7, '#ffdf96')
      ctx.restore()
      const shade = ctx.createRadialGradient(
        width / 2,
        height / 2,
        height * 0.2,
        width / 2,
        height / 2,
        Math.hypot(width, height) * 0.53,
      )
      shade.addColorStop(0, '#08071900')
      shade.addColorStop(1, '#04081982')
      ctx.fillStyle = shade
      ctx.fillRect(0, 0, width, height)
    }
    frame = requestAnimationFrame(draw)
    return () => cancelAnimationFrame(frame)
  }, [])

  return (
    <canvas
      ref={canvas}
      aria-label="酒馆地图 · 点击人物或物品查看操作"
      onMouseMove={(e) => {
        hover.current = cell(e)
      }}
      onMouseLeave={() => {
        hover.current = null
      }}
      onClick={onClick}
    />
  )
}
