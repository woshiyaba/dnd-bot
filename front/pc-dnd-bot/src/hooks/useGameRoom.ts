import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { ApiError, roomApi } from '../api/client'
import type {
  Action,
  Direction,
  Receipt,
  RollAnimation,
  RoomCredential,
  RoomEvent,
  Snapshot,
} from '../types/game'
import { diceTypeForExpression } from '../utils/dice'

function statusMessage(code: number) {
  return code === 401 ? '房间凭据已失效。' : '房间已解散或服务已重启。'
}

export function useGameRoom(credential: RoomCredential, onExpired: (reason: string) => void) {
  const api = useMemo(() => roomApi(credential), [credential])
  const socket = useRef<WebSocket | null>(null)
  const seq = useRef(0)
  const [connected, setConnected] = useState(false)
  const [snapshot, setSnapshot] = useState<Snapshot>()
  const [error, setError] = useState('')
  const [throwing, setThrowing] = useState<RollAnimation | null>(null)
  const [starting, setStarting] = useState(false)
  const accept = useCallback((next: Snapshot) => {
    setSnapshot((old) => (old && old.revision > next.revision ? old : next))
  }, [])
  const report = useCallback(
    (reason: unknown) => {
      if (reason instanceof ApiError && [401, 404].includes(reason.status)) {
        onExpired(statusMessage(reason.status))
      } else {
        setError(reason instanceof Error ? reason.message : '请求失败。')
      }
    },
    [onExpired],
  )

  useEffect(() => {
    let active = true
    let heartbeat: number
    let reconnect: number
    // 握手被拒的浏览器可能只给出 1006，用同一身份的 HTTP 请求识别无效房间。
    async function connect() {
      try {
        const view = await api.read()
        if (!active) return
        accept(view)
      } catch (reason) {
        if (!active) return
        if (reason instanceof ApiError && [401, 404].includes(reason.status)) return report(reason)
        reconnect = window.setTimeout(connect, 1800)
        return
      }
      const ws = new WebSocket(api.socket)
      socket.current = ws
      seq.current = 0
      ws.onopen = () => {
        ws.send(JSON.stringify({ type: 'auth', token: credential.accessToken }))
        heartbeat = window.setInterval(() => {
          if (ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ type: 'ping' }))
        }, 10000)
      }
      ws.onmessage = (message) => {
        if (!active) return
        const event: RoomEvent = JSON.parse(message.data)
        if (event.type === 'room_updated' || event.type === 'world_view') {
          accept(event.payload)
          setConnected(true)
        } else if (event.type === 'position_frame') {
          const { positions, revision } = event.payload
          setSnapshot((old) => {
            if (old?.phase !== 'exploring' || old.revision >= revision) return old
            // 只有视野中的角色及其顺序都没变，服务端才会发位置帧。
            const actors = old.actors.map((actor, i) => ({ ...actor, ...positions[i] }))
            return { ...old, revision, actors }
          })
        } else if (event.type === 'action_result' && event.payload.status === 'rejected') {
          setError(event.payload.reason ?? '该行动已失效。')
        }
      }
      ws.onclose = ({ code }) => {
        window.clearInterval(heartbeat)
        if (!active) return
        setConnected(false)
        if (code === 4401 || code === 4404) return onExpired(statusMessage(code - 4000))
        reconnect = window.setTimeout(connect, 1300)
      }
    }
    void connect()
    return () => {
      active = false
      window.clearTimeout(reconnect)
      window.clearInterval(heartbeat)
      socket.current?.close()
    }
  }, [api, accept, credential.accessToken, onExpired, report])

  const move = useCallback((direction: Direction | 'stop') => {
    if (socket.current?.readyState === WebSocket.OPEN) {
      socket.current.send(JSON.stringify({ type: 'move', direction, seq: ++seq.current }))
    }
  }, [])

  async function start() {
    setStarting(true)
    setError('')
    try {
      accept(await api.start())
    } catch (reason) {
      report(reason)
    } finally {
      setStarting(false)
    }
  }

  async function submit(request: Promise<unknown>) {
    setError('')
    try {
      await request
      return true
    } catch (reason) {
      report(reason)
      return false
    }
  }

  function check(receipt: Receipt) {
    if (receipt.status === 'rejected') throw new Error(receipt.reason ?? '该行动已失效。')
    return receipt
  }

  const world = snapshot?.phase !== 'lobby' ? snapshot : undefined
  const pending = world?.roll
  const prompt: RollAnimation | null = pending
    ? {
        key: pending.roll_request_id,
        diceType: diceTypeForExpression(pending.expression),
        expression: pending.expression,
        phase: 'ready',
        prompt: pending.purpose,
      }
    : null
  const dismiss = useCallback(() => setThrowing(null), [])

  async function roll() {
    if (!connected || !prompt || throwing) return
    const animation: RollAnimation = { ...prompt, phase: 'rolling' }
    setThrowing(animation)
    setError('')
    try {
      const { dice } = check(await api.roll(prompt.key))
      setThrowing(dice ? { ...animation, result: dice } : null)
    } catch (reason) {
      setThrowing(null)
      report(reason)
    }
  }

  return {
    snapshot,
    connected,
    move,
    start,
    starting,
    error,
    dismissError: () => setError(''),
    animation: throwing ?? prompt,
    roll,
    dismiss,
    leave: () => submit(api.leave()),
    send: (text: string) => submit(api.message(text)),
    retry: (id: string) => submit(api.retry(id)),
    act: (action: Action, text?: string) =>
      submit(api.action(action, world?.combat?.turn_id, text).then(check)),
  }
}

export type RoomClient = ReturnType<typeof useGameRoom>
