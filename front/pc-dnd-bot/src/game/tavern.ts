import type { Actor, Item, Prop } from '../types/game'
import { painter, texture } from './painting'

export const TILE = 32
const edge = '#211522',
  brown = '#643528',
  gold = '#eda751',
  snow = '#fbeac8'

// 地板、石墙和固定灯光预先绘制，每个房间只缓存一张底图。
export function floor(tiles: string[]) {
  const base = document.createElement('canvas')
  base.width = tiles[0].length * TILE
  base.height = tiles.length * TILE
  const ctx = base.getContext('2d')!
  const { box, poly, wash, ellipse, glow } = painter(ctx)
  const rand = texture(31)
  box(0, 0, base.width, base.height, '#371f22')
  for (let y = 0; y < base.height; y += 8) {
    for (let x = -Math.floor(rand() * 36); x < base.width; x += 44) {
      box(x, y, 43, 7, ['#804531', '#915036', '#784532', '#844b38'][Math.floor(rand() * 4)])
      box(x, y, 43, 1, '#ffbb6838')
      for (let j = 0; j < 4; j++)
        box(x + rand() * 31, y + 2 + rand() * 4, 1 + rand() * 9, 1, '#46223845')
      box(x + 1, y + 3, 1, 1, '#321f26')
      box(x + 41, y + 3, 1, 1, '#321f26')
    }
  }
  function rug(x: number, y: number, w: number, h: number) {
    const red = '#8e3533'
    for (let j = 0; j < h; j += 3) box(x - 4, y + j, w + 8, 2, '#c8915d')
    box(x, y, w, h, red)
    for (const i of [2, 5]) {
      ctx.strokeStyle = '#d69858'
      ctx.strokeRect(x + i + 0.5, y + i + 0.5, w - i * 2, h - i * 2)
    }
    for (let v = 10; v < h - 8; v += 12)
      for (let u = 10; u < w - 8; u += 12) {
        poly('#dc654645', x + u, y + v - 3, x + u + 3, y + v, x + u, y + v + 3, x + u - 3, y + v)
      }
    const cx = x + w / 2,
      cy = y + h / 2
    for (const d of [29, 24, 9])
      poly(d === 24 ? red : '#c79055', cx, cy - d, cx + d, cy, cx, cy + d, cx - d, cy)
  }
  rug(213, 149, 150, 118)
  rug(212, 321, 58, 106)
  rug(91, 289, 104, 77)
  rug(351, 253, 92, 84)
  for (let i = 0; i < 4700; i++)
    box(rand() * base.width, rand() * base.height, 1, 1, rand() > 0.5 ? '#faaf5330' : '#170d193c')
  for (let j = 0; j < tiles.length; j++)
    for (let i = 0; i < tiles[j].length; i++) {
      const x = i * TILE,
        y = j * TILE
      if (tiles[j][i] !== '#') {
        if (tiles[j - 1]?.[i] === '#') box(x, y, 32, 22, wash(y, 22, '#0f1227b9', '#05061600'))
        if (tiles[j][i - 1] === '#') box(x, y, 10, 32, '#190f222b')
        if (tiles[j][i + 1] === '#') box(x + 22, y, 10, 32, '#190f222b')
        continue
      }
      box(x, y, 32, 32, edge)
      for (let row = 0; row < 4; row++)
        for (let col = 0; col < 2; col++) {
          const a = x + col * 16,
            b = y + row * 8
          box(a, b, 15, 7, rand() > 0.5 ? '#514051' : '#463849')
          box(a + 1, b, 13, 1, '#725d64')
          box(a + 2, b + 1, 3, 1, '#7c615c')
        }
      box(x, y, 32, 6, edge)
      box(x, y + 1, 32, 2, brown)
      if (i % 3 === 0 || i === 22) {
        box(x, y, 6, 32, edge)
        box(x + 1, y + 2, 3, 28, brown)
      }
      if (j === 0 && [4, 9, 13, 18].includes(i)) {
        box(x + 6, y + 3, 20, 27, edge)
        box(x + 8, y + 5, 16, 22, wash(y, 23, '#15214a', '#71c4f5'))
        box(x + 15, y + 5, 2, 22, edge)
        box(x + 8, y + 14, 16, 2, edge)
        box(x + 4, y + 28, 24, 4, brown)
        for (let s = 0; s < 12; s++) box(x + 8 + rand() * 15, y + 6 + rand() * 20, 1, 1, '#fff')
        poly('#81c6ff32', x + 8, y + 32, x + 24, y + 32, x + 47, y + 77, x + 12, y + 76)
        glow(x + 16, y + 21, 48, '#75aeff70')
      }
      if ((i === 0 || i === 15 || i === 22) && j % 4 === 2) {
        box(x + 12, y + 6, 8, 20, edge)
        box(x + 10, y + 8, 12, 3, brown)
        box(x + 12, y + 10, 8, 10, gold)
        box(x + 14, y + 11, 4, 8, '#fff8b1')
        glow(x + 16, y + 15, 64, '#ff9e358c')
      }
    }
  // 洒落的纸片和磨损
  for (const [x, y] of [
    [103, 211],
    [384, 115],
    [620, 160],
    [198, 296],
    [536, 311],
  ]) {
    ellipse(x, y, 8, 4, '#25142066')
    poly('#c79865', x - 7, y - 3, x + 3, y - 6, x + 6, y, x - 4, y + 3)
    box(x - 3, y - 2, 5, 1, brown)
  }
  return base
}

export function furniture(ctx: CanvasRenderingContext2D, prop: Prop, t: number) {
  const { box, ellipse, poly, glow } = painter(ctx)
  const x = prop.x * TILE,
    y = prop.y * TILE
  ctx.save()
  ctx.translate(x, y)
  if (!prop.open) ellipse(16, 26, 17, 7, '#1709198f')
  if (prop.kind === 'table' || prop.kind === 'counter') {
    const width = prop.kind === 'table' ? 30 : 32
    box(3, 15, 5, 15, edge)
    box(23, 15, 5, 15, edge)
    box(0, 1, 32, 23, edge)
    box(1, 3, width, 18, brown)
    for (let j = 0; j < 3; j++) {
      box(1, 2 + j * 5, width, 4, '#bb6b38')
      box(1, 2 + j * 5, width, 1, '#e79850')
      box(7 + j * 4, 4 + j * 5, 6, 1, '#96502f')
    }
    box(2, 19, 28, 1, '#8e4728')
    if (prop.name === '橡木桌') {
      ellipse(20, 9, 8, 5, '#744937')
      ellipse(20, 8, 8, 4, snow)
      ellipse(20, 8, 5, 3, '#8d4535')
      box(18, 6, 4, 2, '#e4853b')
      box(5, 5, 5, 7, brown)
      box(5, 5, 5, 2, snow)
    }
    if (prop.name === '吧台') {
      box(2, 23, 28, 6, '#743b2e')
      if (prop.x % 2 === 0) {
        for (let i = 0; i < 3; i++) {
          box(6 + i * 7, 4, 5, 9, i === 1 ? '#713348' : '#3a5c49')
          box(7 + i * 7, 0, 3, 6, i === 1 ? '#713348' : '#3a5c49')
          box(6 + i * 7, 7, 5, 3, '#eec17e')
        }
      } else {
        ellipse(21, 10, 5, 3, edge)
        box(20, 1, 3, 10, snow)
        ellipse(21, -2, 2, 4, '#fff0a8')
        glow(21, 0, 47, '#ff993a90')
      }
    }
  }
  if (prop.kind === 'shelf') {
    box(0, -6, 32, 34, edge)
    for (let j = 0; j < 3; j++) {
      box(0, j * 10 + 2, 32, 3, brown)
      box(1, j * 10 + 2, 30, 1, gold)
      for (let i = 0; i < 4; i++) {
        const c = ['#9f4b42', '#b37835', '#618367', '#75567b'][(i + j) % 4]
        box(3 + i * 7, j * 10 - 4, 5, 6, c)
        box(4 + i * 7, j * 10 - 6, 3, 4, c)
        box(4 + i * 7, j * 10 - 3, 1, 3, '#ffffff72')
      }
    }
  }
  if (prop.kind === 'hearth') {
    box(-8, -11, 48, 13, edge)
    box(-6, -9, 44, 11, brown)
    box(-8, -11, 48, 2, '#cb7951')
    box(-3, 1, 38, 24, edge)
    for (let i = 0; i < 4; i++) {
      for (const dx of [-4, 28]) box(dx, 2 + i * 6, 8, 5, i % 2 ? '#67525c' : '#99715e')
    }
    box(-5, 26, 42, 4, '#744f43')
    box(5, 21, 22, 4, '#be4625')
    for (let i = 0; i < 6; i++) {
      const h = 9 + Math.sin(t * 0.007 + i * 12.89) * 6 + Math.cos(i * 8) * 2
      poly('#f87828', 6 + i * 3, 23, 9 + i * 3, 20 - h, 13 + i * 3, 23)
      poly('#fff395', 7 + i * 3, 23, 10 + i * 3, 22 - h * 0.5, 12 + i * 3, 23)
    }
    glow(16, 18, 104 + Math.sin(t * 0.006) * 3, '#fa6f1da0')
    glow(16, 18, 34, '#ffb52580')
  }
  if (prop.kind === 'chest') {
    box(2, 3, 28, 24, edge)
    box(4, 5, 24, 19, '#aa5435')
    box(4, 12, 24, 3, edge)
    box(6, 5, 3, 20, gold)
    box(23, 5, 3, 20, gold)
    box(13, 10, 6, 7, gold)
    box(15, 12, 2, 4, edge)
  }
  if (prop.kind === 'barrel' || prop.kind === 'sink') {
    box(4, 6, 24, 17, edge)
    ellipse(16, 22, 12, 7, edge)
    box(5, 6, 22, 18, brown)
    for (let i = 0; i < 5; i++) box(6 + i * 4, 9, 2, 15, '#b86737')
    box(4, 13, 24, 3, '#434156')
    box(4, 20, 24, 3, '#47455b')
    ellipse(16, 7, 12, 6, edge)
    ellipse(16, 7, 10, 5, prop.kind === 'sink' ? '#589ca8' : '#b96a42')
    box(10, 5, 7, 1, snow)
  }
  if (prop.kind === 'door' || prop.kind === 'exit') {
    if (prop.open) {
      box(0, 0, 4, 32, edge)
      box(28, 0, 4, 32, edge)
      box(4, 1, 24, 29, '#bdcab81b')
    } else {
      box(1, -3, 30, 35, edge)
      box(4, 0, 24, 30, brown)
      for (let i = 0; i < 4; i++) box(5 + i * 6, 1, 4, 28, '#955236')
      for (const j of [4, 22]) {
        box(3, j, 26, 4, '#302333')
        box(4, j, 22, 1, '#65505b')
      }
      box(20, 13, 5, 6, edge)
      box(21, 13, 4, 4, gold)
    }
    if (prop.kind === 'exit') {
      glow(16, 28, 35, '#94c4ff71')
      poly('#ceebff', 9, 26, 16, 31, 23, 26)
    }
  }
  ctx.restore()
}

export function treasure(ctx: CanvasRenderingContext2D, item: Item, x: number, y: number, t: number) {
  const { box, ellipse, glow } = painter(ctx)
  ctx.save()
  ctx.translate(x, y)
  ellipse(0, 4, 7, 2, '#230d2099')
  if (item.kind === 'cup') {
    box(-6, -6, 12, 7, edge)
    box(-4, -4, 8, 7, edge)
    box(-5, -6, 10, 6, '#a399aa')
    box(-4, -5, 2, 5, snow)
    box(-3, 0, 6, 2, snow)
    box(-1, 1, 2, 3, snow)
    box(-4, 4, 8, 1, snow)
    ellipse(0, -7, 6, 2, snow)
    ellipse(0, -7, 4, 1, '#7b3249')
  } else {
    const color = { potion: '#df5247', jug: '#edaa38', antidote: '#59ceb6', vial: '#ad88df' }[item.kind]
    ellipse(0, 0, 7, 6, edge)
    ellipse(0, -1, 6, 5, color)
    box(-3, -10, 6, 5, '#b7a596')
    box(-3, -11, 6, 2, gold)
    box(-4, -3, 2, 3, snow)
  }
  const a = 2 + Math.round(Math.cos(t * 0.004))
  box(8 - a, -9, a * 2 + 1, 1, '#fff5a1')
  box(8, -9 - a, 1, a * 2 + 1, '#fff5a1')
  glow(2, -4, 18, '#fcdb6f54')
  ctx.restore()
}

export function person(
  ctx: CanvasRenderingContext2D,
  actor: Actor,
  isMe: boolean,
  t: number,
  walk: boolean,
) {
  const { box, ellipse, poly } = painter(ctx)
  const color = actor.color,
    boot = walk ? Math.round(Math.sin(t * 0.033) * 2) : 0
  ellipse(16, 26, 13, 5, '#1d1024ad')
  if (isMe) {
    ellipse(16, 26, 14, 6, '#fed278')
    ellipse(16, 26, 12, 5, '#754c35')
  }
  ctx.save()
  if (actor.hp === 0) {
    ctx.translate(0, 30)
    ctx.rotate(-Math.PI / 2)
  }
  ctx.translate(0, -Math.abs(boot))
  for (const s of [-1, 1]) {
    box(13 + s * 5, 21 + s * boot, 6, 8, edge)
    box(14 + s * 5, 25 + s * boot, 4, 2, brown)
  }
  poly(edge, 10, 10, 22, 10, 28, 24, 4, 24)
  poly(color, 11, 12, 21, 12, 26, 22, 6, 22)
  box(9, 15, 14, 8, color)
  box(8, 19, 16, 3, brown)
  box(14, 19, 4, 3, gold)
  box(6, 16, 4, 5, edge)
  box(22, 16, 4, 5, edge)
  box(6, 15, 4, 5, '#eab78d')
  box(22, 15, 4, 5, '#eab78d')
  box(7, 1, 18, 13, edge)
  box(9, 0, 14, 16, edge)
  box(9, 3, 14, 10, '#f1b57f')
  box(11, 12, 10, 2, '#ed9e6c')
  for (const dx of [11, 19]) {
    box(dx, 8, 2, 3, edge)
    box(dx, 8, 1, 1, snow)
  }
  if (actor.kind === 'player') {
    box(5, 0, 22, 7, edge)
    box(8, -3, 16, 6, edge)
    box(6, 2, 20, 4, color)
    box(9, -2, 14, 5, color)
    box(7, 4, 18, 2, gold)
    box(15, 1, 2, 5, snow)
    box(7, 6, 2, 7, color)
    box(23, 6, 2, 7, color)
    box(9, 15, 14, 2, '#ffe291')
  } else if (actor.name === '商人') {
    box(5, 1, 22, 5, edge)
    box(8, -3, 16, 6, edge)
    box(9, -2, 14, 5, color)
    box(7, 2, 18, 3, '#ce783b')
    box(13, 11, 6, 3, brown)
    box(12, 13, 8, 2, brown)
    box(14, 15, 4, 2, brown)
  } else if (actor.name === '老板') {
    box(7, 1, 18, 5, '#ad754f')
    box(9, 0, 14, 3, '#e6ae75')
    box(8, 10, 3, 5, '#e5b688')
    box(21, 10, 3, 5, '#e5b688')
    box(11, 13, 10, 4, '#e5b688')
    box(13, 16, 6, 3, '#cf9867')
  } else {
    box(6, 2, 20, 5, '#3a2640')
    box(8, -1, 16, 5, '#50354a')
    box(9, 4, 6, 4, '#50354a')
    box(8, 8, 2, 5, '#3a2640')
    box(22, 8, 2, 5, '#3a2640')
    box(12, 16, 8, 7, snow)
  }
  ctx.restore()
}
