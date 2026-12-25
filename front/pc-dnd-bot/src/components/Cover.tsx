import { useEffect, useRef, type ReactNode } from 'react'
import { snowfall, winter } from '../game/winter'

export function Cover({ children }: { children: ReactNode }) {
  const canvas = useRef<HTMLCanvasElement>(null)
  useEffect(() => {
    const ctx = canvas.current!.getContext('2d')!
    const inn = document.createElement('canvas')
    inn.width = 640
    inn.height = 360
    winter(inn.getContext('2d')!)
    let frame: number
    let last = -100
    function draw(time: number) {
      if (time - last > 48) {
        ctx.drawImage(inn, 0, 0)
        snowfall(ctx, time)
        last = time
      }
      if (!window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
        frame = requestAnimationFrame(draw)
      }
    }
    draw(0)
    return () => cancelAnimationFrame(frame)
  }, [])

  return (
    <main className="cover">
      <canvas ref={canvas} width="640" height="360" aria-hidden="true" />
      <div className="brand">
        <img width="30" height="30" alt="" src="/favicon.svg" />
        骰与故事
      </div>
      {children}
    </main>
  )
}
