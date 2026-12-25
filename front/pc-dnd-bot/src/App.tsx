import { useCallback, useState } from 'react'
import './App.css'
import { Cover } from './components/Cover'
import { DiceAnimator } from './components/DiceAnimator'
import { GameScreen } from './components/GameScreen'
import { LobbyScreen } from './components/LobbyScreen'
import { useGameRoom } from './hooks/useGameRoom'
import type { RoomAuthResponse, RoomCredential, Snapshot } from './types/game'

const STORAGE_KEY = 'snow-tavern-room'

function readCredential(): RoomCredential | null {
  const raw = localStorage.getItem(STORAGE_KEY)
  return raw ? JSON.parse(raw) : null
}

export default function App() {
  const [saved, setSaved] = useState(readCredential)
  const [view, setView] = useState<'home' | 'create' | 'join' | 'room'>(() =>
    saved && !new URLSearchParams(location.search).has('campaign') ? 'room' : 'home',
  )
  const [notice, setNotice] = useState(
    new URLSearchParams(location.search).has('campaign') ? '该剧本已下线。' : '',
  )

  function authenticate(response: RoomAuthResponse) {
    const credential = {
      roomCode: response.room.room_code,
      accessToken: response.access_token,
      member: response.member,
    }
    localStorage.setItem(STORAGE_KEY, JSON.stringify(credential))
    setSaved(credential)
    setView('room')
  }

  const exit = useCallback(
    (message: string) => {
      if (readCredential()?.accessToken === saved?.accessToken) localStorage.removeItem(STORAGE_KEY)
      setSaved(null)
      setView('home')
      setNotice(message)
    },
    [saved],
  )

  function next(mode: 'create' | 'join' | 'room') {
    history.replaceState(null, '', location.pathname)
    setNotice('')
    setView(mode)
  }

  if (saved && view === 'room') {
    return <Room credential={saved} onExit={exit} onPause={() => setView('home')} />
  }

  return (
    <Cover>
      {view === 'create' || view === 'join' ? (
        <LobbyScreen mode={view} onAuthenticated={authenticate} onBack={() => setView('home')} />
      ) : (
        <section className="menu">
          <div className="eyebrow">短篇冒险　·　1 – 4 人</div>
          <h1>雪夜酒馆</h1>
          <p>
            暴雪封住了山路。
            <br />
            炉火旁，有人悄悄换了一只酒杯。
          </p>
          {notice && <div role="alert">{notice}</div>}
          {saved && (
            <button className="gold" onClick={() => next('room')}>
              继续冒险　{saved.roomCode}
            </button>
          )}
          <button className={!saved ? 'gold' : ''} onClick={() => next('create')}>
            创建房间
          </button>
          <button onClick={() => next('join')}>加入房间</button>
          {saved && <small>进入新房间会替换本机的恢复凭据。</small>}
        </section>
      )}
    </Cover>
  )
}

function Room({
  credential,
  onExit,
  onPause,
}: {
  credential: RoomCredential
  onExit: (reason: string) => void
  onPause: () => void
}) {
  const client = useGameRoom(credential, onExit)
  const { snapshot, error, starting, connected } = client
  const isHost = credential.member.is_host

  async function leave() {
    if (await client.leave()) onExit('')
  }

  return (
    <>
      {!snapshot || snapshot.phase === 'lobby' ? (
        <Cover>
          <section className="panel small">
            <header>
              <h2>雪夜酒馆</h2>
              <button className="bare" onClick={connected ? leave : onPause}>
                {connected ? (isHost ? '解散房间' : '离开房间') : '返回首页'}
              </button>
            </header>
            <p>邀请同伴输入下方房间码，也可以独自出发。</p>
            <RoomCode code={credential.roomCode} />
            {snapshot && <Members room={snapshot} />}
            <small>开局后掉线，若同伴仍在线，AI 会自主接管你的角色。全员离线时暂停。</small>
            {isHost ? (
              <button className="gold" disabled={!connected || starting} onClick={client.start}>
                {starting ? '正在进入酒馆…' : '开始冒险'}
              </button>
            ) : (
              <p>等房主开始冒险，入场后无法加入新成员。</p>
            )}
          </section>
        </Cover>
      ) : (
        <GameScreen room={snapshot} client={client} onPause={onPause} onClose={() => onExit('')} />
      )}
      {!connected && (
        <div className="network" role="status">
          正在连接房间…
        </div>
      )}
      {error && (
        <div className="notice" role="alert">
          {error}
          <button className="bare" onClick={client.dismissError} aria-label="关闭提示">
            ×
          </button>
        </div>
      )}
      <DiceAnimator animation={client.animation} onRoll={client.roll} onComplete={client.dismiss} />
    </>
  )
}

function RoomCode({ code }: { code: string }) {
  const [message, setMessage] = useState('复制房间码')
  async function copy() {
    try {
      await navigator.clipboard.writeText(code)
      setMessage('已复制')
    } catch {
      setMessage('请手动复制房间码')
    }
  }
  return (
    <div className="room-code">
      <strong>{code}</strong>
      <button className="bare" onClick={copy}>
        {message}
      </button>
    </div>
  )
}

function Members({ room }: { room: Snapshot }) {
  return (
    <div className="party">
      {room.members.map((m) => (
        <div key={m.user_id}>
          <i style={{ background: m.character.color }} />
          <b>{m.display_name}</b>
          <small>
            {m.character.race} · {m.character.char_class}
          </small>
          <span>
            {m.is_host && '房主 · '}
            {m.is_online ? '在线' : '离线'}
          </span>
        </div>
      ))}
      <small>
        队伍人数　{room.members.length} / {room.max_players}
      </small>
    </div>
  )
}
