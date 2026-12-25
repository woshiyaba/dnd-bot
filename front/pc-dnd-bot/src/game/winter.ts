import { painter, texture } from './painting'

// 酒馆外景。固定 640 × 360 画幅，雪和炊烟单独绘制。
export function winter(ctx: CanvasRenderingContext2D) {
  const { box, poly, ellipse, wash, glow } = painter(ctx)
  const random = texture(74)
  const beam = '#251e31'
  const dark = '#14172b'
  const snow = '#bbdcf7'
  box(0, 0, 640, 360, wash(0, 360, '#0c1834', '#356398', '#839ad0', '#3b5487', '#091731'))
  for (let i = 0; i < 240; i++) box(random() * 640, random() * 140, 1, 1, '#f3fcff8a')
  glow(323, 83, 90, '#beedff9f')
  ellipse(323, 83, 21, 21, '#fcf6da')
  for (let i = 0; i < 22; i++) {
    const x = random() * 640,
      y = 60 + random() * 80
    ellipse(x, y, 23 + random() * 65, 1 + random() * 3, '#8aadd555')
  }
  for (let layer = 0; layer < 3; layer++) {
    const tone = ['#536e9b', '#344e80', '#273860'][layer]
    for (let x = -70; x < 720; x += 50 + random() * 60) {
      const y = 86 + layer * 31 + random() * 50
      poly(tone, x - 128, y + 97, x - 12, y + 16, x, y, x + 54, y + 51, x + 124, y + 92)
      poly(
        '#accee145',
        x - 39,
        y + 35,
        x - 12,
        y + 16,
        x,
        y,
        x + 54,
        y + 51,
        x + 11,
        y + 21,
        x + 23,
        y + 39,
        x - 3,
        y + 17,
        x - 17,
        y + 36,
        x - 14,
        y + 22,
      )
    }
  }
  function pine(x: number, y: number, h: number, trunk: string, cap: string) {
    box(x - h * 0.025, y - h * 0.82, h * 0.05, h * 0.82, trunk)
    for (let i = 0; i < 7; i++) {
      const top = y - h + i * h * 0.1
      const w = h * (0.044 + 0.028 * i)
      const bottom = top + h * (0.16 + 0.021 * i)
      poly(
        trunk,
        x,
        top,
        x - w * 0.73,
        bottom - h * 0.052,
        x - w,
        bottom,
        x,
        bottom - h * 0.025,
        x + w,
        bottom - h * 0.01,
        x + w * 0.8,
        bottom - h * 0.03,
      )
      poly(
        cap,
        x,
        top,
        x - w * 0.76,
        bottom - h * 0.048,
        x - w * 0.35,
        bottom - h * 0.074,
        x - w * 0.44,
        bottom - h * 0.055,
        x + w * 0.25,
        bottom - h * 0.095,
        x + w * 0.68,
        bottom - h * 0.07,
      )
      for (let j = 0; j < w * 0.24; j++)
        box(x + (random() - 0.5) * 1.8 * w, bottom - random() * h * 0.05, w * 0.14, h * 0.018, trunk)
    }
  }
  for (let x = 0; x < 660; x += 8) pine(x, 225 + random() * 12, 24 + random() * 70, '#192946', '#2a4168')
  box(0, 217, 640, 143, wash(217, 143, '#5478ab', '#809dcb', '#455d90', '#1b3058'))
  for (let i = 0; i < 100; i++)
    ellipse(random() * 640, 218 + random() * 150, 6 + random() * 28, 1 + random() * 3, '#8aadd536')
  for (let x = 0; x < 660; x += 26) {
    if (x < 356 || x > 546) pine(x, 249 + random() * 15, 75 + random() * 95, '#10203e', '#426191')
  }
  // 山路与背光
  ellipse(459, 274, 149, 16, '#243659')
  poly(
    '#597194',
    418,
    259,
    468,
    261,
    490,
    277,
    468,
    298,
    403,
    321,
    506,
    360,
    325,
    360,
    345,
    326,
    437,
    290,
    450,
    273,
  )
  glow(438, 249, 124, '#ff974263')
  function shingles(x: number, y: number, w: number, h: number) {
    box(x, y, w, h, beam)
    for (let j = y; j < y + h - 3; j += 5) {
      box(x, j, w, 4, random() > 0.55 ? '#743f36' : '#8d523a')
      box(x + random() * (w - 14), j, 13, 1, '#ba704a')
    }
    for (let j = x; j < x + w; j += 32) {
      box(j, y, 5, h, beam)
      box(j + 1, y, 1, h, '#64372d')
    }
  }
  function pane(x: number, y: number, w: number, h: number) {
    box(x - 4, y - 3, w + 8, h + 7, beam)
    box(x - 2, y - 1, w + 4, h + 3, '#934227')
    box(x, y, w, h, wash(y, h, '#ce5c25', '#ffbd43', '#fff6a6'))
    box(x + w / 2 - 1, y, 2, h, '#502128')
    box(x, y + h * 0.39, w, 2, '#632731')
    box(x - 4, y + h + 1, w + 8, 2, '#e1844f')
    box(x - 5, y + h + 3, w + 9, 1, beam)
    glow(x + w / 2, y + h / 2, w * 1.9, '#ff8e3548')
  }
  function roof(x: number, y: number, w: number, h: number, slope: number) {
    poly(beam, x, y, x + w, y, x + w + slope, y + h + 8, x - slope, y + h + 8)
    poly('#5675a1', x, y, x + w, y, x + w + slope, y + h, x - slope, y + h)
    poly(
      wash(y, h, '#bfdef5', '#799fcd', '#54759e'),
      x,
      y,
      x + w,
      y,
      x + w + slope - 5,
      y + h - 4,
      x - slope + 6,
      y + h - 3,
    )
    for (let i = 0; i < w; i++) {
      const v = random(),
        u = x - slope * v + (w + 2 * slope * v - 8) * random()
      box(u, y + v * (h - 3), 2 + random() * 8, 1, '#bbdaf350')
    }
    for (let i = x - slope; i < x + w + slope; i += 5) {
      const n = Math.floor(random() * 4)
      box(i, y + h - 3, 6, 4 + n, '#9ebfe1')
      box(i + 1, y + h + 1, 1, n * 2, '#6584ae')
    }
    box(x - 2, y - 3, w + 4, 6, snow)
  }
  function peak(x: number, y: number, w: number, h: number) {
    poly('#54312e', x - w, y + h, x, y, x + w, y + h)
    for (let i = 5; i < h; i += 5) box(x - (w * i) / h, y + i, ((w * i) / h) * 2, 4, '#783f32')
    for (const sign of [-1, 1]) {
      const z = x + (w + 8) * sign
      poly(dark, x, y - 7, z, y + h, z, y + h + 12, x, y + 13)
      poly('#754331', x, y + 3, z, y + h + 5, z, y + h + 8, x, y + 10)
      poly('#6088b7', x, y - 12, z, y + h - 5, z, y + h + 3, x, y)
      poly(snow, x, y - 13, z + 2 * sign, y + h - 4, z, y + h, x, y - 7)
    }
    box(x - 3, y - 13, 6, 6, snow)
  }
  function lamp(x: number, y: number) {
    glow(x, y, 34, '#ff8b387d')
    box(x - 5, y - 7, 10, 15, beam)
    box(x - 3, y - 5, 6, 10, '#fff5b4')
    box(x - 6, y - 7, 12, 2, '#a37244')
    box(x - 5, y + 6, 10, 2, '#bb5722')
    glow(x, y, 13, '#ffbe5966')
  }
  // 大屋、石烟囱、背坡卧室
  shingles(346, 159, 212, 102)
  for (let i = 0; i < 3; i++) {
    for (let x = 344 - (i % 2) * 5; x < 558; x += 12)
      box(x, 245 + i * 6, 11, 5, random() > 0.5 ? '#48465a' : '#3a3848')
  }
  roof(360, 112, 182, 63, 26)
  box(505, 75, 20, 63, beam)
  for (let j = 77; j < 132; j += 6) {
    box(506, j, 18, 5, '#5e4350')
    box(509 + random() * 8, j, 2, 5, beam)
  }
  box(502, 72, 26, 6, dark)
  box(501, 68, 28, 5, snow)
  for (const x of [377, 510]) {
    shingles(x - 16, 134, 32, 27)
    peak(x, 116, 18, 23)
    pane(x - 7, 137, 14, 17)
  }
  for (const x of [358, 389, 484, 519]) pane(x, 196, 18, 27)
  roof(358, 181, 177, 10, 19)
  // 入口山墙和阁楼
  shingles(407, 167, 64, 101)
  peak(439, 85, 37, 84)
  box(411, 159, 56, 5, beam)
  box(436, 104, 6, 64, beam)
  for (const s of [-1, 1]) {
    poly(beam, 439, 167, 439 + 30 * s, 138, 439 + 30 * s, 146, 439, 173)
    pane(432 + 12 * s, 167, 14, 21)
  }
  pane(431, 126, 16, 20)
  box(421, 207, 36, 60, dark)
  box(425, 210, 28, 56, '#712f22')
  for (let j = 426; j < 453; j += 4) box(j, 210, 2, 56, '#a4532b')
  pane(433, 215, 12, 16)
  box(446, 242, 3, 3, '#ffe76d')
  roof(418, 192, 42, 13, 15)
  lamp(414, 226)
  lamp(464, 226)
  for (let i = 0; i < 3; i++) {
    box(413 - 4 * i, 262 + 5 * i, 52 + i * 8, 6, beam)
    box(413 - 4 * i, 262 + 5 * i, 52 + i * 8, 2, '#d68d64')
  }
  for (const x of [345, 521]) {
    box(x, 240, 38, 4, dark)
    box(x, 239, 38, 2, snow)
    for (let i = 0; i < 38; i += 7) box(x + i, 243, 2, 19, dark)
  }
  for (let i = 0; i < 19; i++)
    ellipse(
      428 + Math.sin(i * 0.6) * 20 + (i % 2) * 6 - i * 2,
      278 + i * 4,
      1.8 + i * 0.05,
      1,
      '#21355992',
    )
  pine(600, 293, 213, '#101e3b', '#5479ae')
  pine(287, 293, 148, '#152647', '#5c82ad')
  pine(660, 331, 330, '#081323', '#2c486c')
  pine(225, 337, 203, '#0e1e38', '#37557d')
  for (let i = 0; i < 9; i++)
    pine(i * 25, 351 + random() * 36, 170 + random() * 170, '#0d1c32', '#233958')
  for (const x of [320, 548]) {
    const y = x < 400 ? 310 : 313
    box(x - 3, y - 68, 6, 70, dark)
    box(x - 6, y - 67, 34, 4, dark)
    box(x + 21, y - 63, 2, 12, dark)
    box(x - 6, y - 69, 34, 3, snow)
    lamp(x + 22, y - 47)
    ellipse(x, y + 1, 16, 2, '#203754')
    glow(x + 22, y - 9, 31, '#ec9e6533')
  }
  pine(123, 380, 342, '#081323', '#172c49')
  pine(629, 383, 159, '#081323', '#1a3050')
  box(0, 0, 640, 360, wash(283, 77, '#07132500', '#071325ab'))
}

export function snowfall(ctx: CanvasRenderingContext2D, time: number) {
  const { ellipse, box } = painter(ctx)
  const random = texture(53)
  for (let i = 0; i < 19; i++) {
    const v = (time * 0.00022 + i / 19) % 1
    ellipse(515 + v * 61 + Math.sin(v * 14) * 6, 67 - v * 70, 4 + v * 11, 3 + v * 6, '#b7ced41c')
  }
  for (let i = 0; i < 400; i++) {
    const z = random()
    const x = (random() * 640 + time * 0.009 * z + 5 * Math.sin(time * 0.0005 + i)) % 640
    const y = (random() * 360 + time * 0.025 * (0.4 + z)) % 360
    box(x, y, z > 0.87 ? 2 : 1, z > 0.87 ? 2 : 1, z > 0.75 ? '#f8fdffb8' : '#c9e7ff75')
  }
}
