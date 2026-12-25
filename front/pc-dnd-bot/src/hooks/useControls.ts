import { useEffect, useEffectEvent } from 'react'
import type { Playing, Direction } from '../types/game'
import type { RoomClient } from './useGameRoom'

const directions: Record<string, Direction> = {
  KeyW: 'up',
  KeyA: 'left',
  KeyS: 'down',
  KeyD: 'right',
}

export function useControls(room: Playing, client: RoomClient, onKey: (key: string) => void) {
  const enabled = client.connected && !client.animation && room.phase !== 'finished'
  const action = useEffectEvent(onKey)
  const step = useEffectEvent((direction: Direction) => {
    const move = room.actions.find((a) => a.kind === 'move' && a.direction === direction)
    if (move) void client.act(move)
  })
  const send = client.move
  useEffect(() => {
    if (!enabled) return
    const keys = new Set<string>()
    let repeat: number

    function refresh() {
      const key = [...keys].at(-1)
      send(key ? directions[key] : 'stop')
    }

    function stop() {
      if (keys.size === 0) return
      keys.clear()
      window.clearInterval(repeat)
      send('stop')
    }

    function down(e: KeyboardEvent) {
      if (
        e.isComposing ||
        e.altKey ||
        e.ctrlKey ||
        e.metaKey ||
        (e.target instanceof HTMLElement && e.target.closest('textarea,input,select,[contenteditable]'))
      )
        return
      const code = e.code
      if (directions[code]) {
        e.preventDefault()
        if (e.repeat) return
        if (room.phase === 'combat') step(directions[code])
        else {
          if (!keys.size) repeat = window.setInterval(refresh, 100)
          keys.add(code)
          refresh()
        }
      } else if (['Space', 'KeyE', 'KeyB', 'Escape'].includes(code)) {
        e.preventDefault()
        if (!e.repeat) action(code)
      }
    }
    function up(e: KeyboardEvent) {
      if (!keys.delete(e.code)) return
      if (!keys.size) window.clearInterval(repeat)
      refresh()
    }

    window.addEventListener('keydown', down)
    window.addEventListener('keyup', up)
    window.addEventListener('blur', stop)
    window.addEventListener('focusin', stop)
    return () => {
      stop()
      window.removeEventListener('keydown', down)
      window.removeEventListener('keyup', up)
      window.removeEventListener('blur', stop)
      window.removeEventListener('focusin', stop)
    }
  }, [enabled, room.phase, send])
}
