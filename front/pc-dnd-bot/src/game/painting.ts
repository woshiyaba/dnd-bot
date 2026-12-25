// 以低分辨率画布做原画，放大时保持像素边缘。
export type Paint = string | CanvasGradient

export function painter(ctx: CanvasRenderingContext2D) {
  function box(x: number, y: number, w: number, h: number, color: Paint) {
    ctx.fillStyle = color
    ctx.fillRect(Math.round(x), Math.round(y), Math.round(w), Math.round(h))
  }
  function poly(color: Paint, ...xy: number[]) {
    ctx.fillStyle = color
    ctx.beginPath()
    for (let i = 0; i < xy.length; i += 2) ctx.lineTo(xy[i], xy[i + 1])
    ctx.closePath()
    ctx.fill()
  }
  function ellipse(x: number, y: number, rx: number, ry: number, color: Paint) {
    ctx.fillStyle = color
    ctx.beginPath()
    ctx.ellipse(x, y, rx, ry, 0, 0, Math.PI * 2)
    ctx.fill()
  }
  function wash(y: number, h: number, ...colors: string[]) {
    const gradient = ctx.createLinearGradient(0, y, 0, y + h)
    colors.forEach((color, i) => gradient.addColorStop(i / (colors.length - 1), color))
    return gradient
  }
  function glow(x: number, y: number, r: number, color: string) {
    const g = ctx.createRadialGradient(x, y, 0, x, y, r)
    g.addColorStop(0, color)
    g.addColorStop(1, color.slice(0, 7) + '00')
    box(x - r, y - r, 2 * r, 2 * r, g)
  }
  return { box, poly, ellipse, wash, glow }
}

// 固定种子，静态纹理在每次重绘时保持一致。
export function texture(seed: number) {
  return () => {
    seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0
    return seed / 4294967296
  }
}
