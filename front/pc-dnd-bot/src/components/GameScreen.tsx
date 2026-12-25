import { useEffect, useRef, useState } from 'react'
import type { RoomClient } from '../hooks/useGameRoom'
import { useControls } from '../hooks/useControls'
import type { Action, Actor, Entity, Item, Playing, Position, Prop } from '../types/game'
import { Board } from './Board'

const tabs = ['附近', '行动', '背包', '角色'] as const
type Tab = (typeof tabs)[number]
const abilityNames = {
  strength: '力量',
  dexterity: '敏捷',
  constitution: '体质',
  intelligence: '智力',
  wisdom: '感知',
  charisma: '魅力',
} as const

function time(s: number) {
  return [Math.floor(s / 60), s % 60].map((n) => String(n).padStart(2, '0')).join(':')
}

function distance(a: Position, b: Position) {
  return Math.abs(a.x - b.x) + Math.abs(a.y - b.y)
}

function aimedAt(a: Action, id: string) {
  return a.target_id === id || a.item_id === id || a.target_ids?.includes(id)
}

function info(entity: Actor | Item | Prop) {
  if ('hp' in entity)
    return (
      '生命 ' +
      entity.hp +
      '/' +
      entity.max_hp +
      ' · 护甲 ' +
      entity.ac +
      (entity.status.length ? ' · ' + entity.status.join('、') : '')
    )
  if ('open' in entity) return (entity.open ? '已打开' : '已关闭') + ' · ' + entity.description
  return entity.description
}

function logId(room: Playing) {
  return room.events.at(-1)?.id + '-' + room.narrations.at(-1)?.event_id
}

function Journal({ room }: { room: Playing }) {
  const log = useRef<HTMLDivElement>(null)
  const following = useRef(true)
  const latest = logId(room)
  useEffect(() => {
    if (log.current && following.current) log.current.scrollTop = log.current.scrollHeight
  }, [latest])
  return (
    <div
      className="journal"
      ref={log}
      role="log"
      onScroll={(e) => {
        const el = e.currentTarget
        following.current = el.scrollHeight - el.scrollTop - el.clientHeight < 24
      }}
    >
      {room.events.map((event) => (
        <article key={event.id}>
          <time>{time(event.elapsed)}</time>
          {event.text}
          {room.narrations
            .filter((n) => n.event_id === event.id)
            .map((n) => (
              <p key={n.event_id}>{n.text}</p>
            ))}
        </article>
      ))}
    </div>
  )
}

function CharacterSheet({ room }: { room: Playing }) {
  const { card } = room
  return (
    <>
      <h3>{card.name}</h3>
      <p>
        等级 {card.level} · {card.race} · {card.char_class}
      </p>
      <div className="stats">
        {Object.entries(abilityNames).map(([key, name]) => (
          <span key={key}>
            {name} <b>{card[key as keyof typeof abilityNames]}</b>
          </span>
        ))}
      </div>
      <p>{card.equipment.join('、')}</p>
      {!!card.skills.length && <h3>技能</h3>}
      {card.skills.map((skill) => (
        <p key={skill.skill_id}>
          {skill.name} · {skill.charges === null ? '不限次数' : '余 ' + skill.charges + ' 次'}
          {skill.cooldown_left > 0 && ' · 冷却 ' + skill.cooldown_left + ' 轮'}
        </p>
      ))}
      {room.evidence.length > 0 && (
        <>
          <h3>调查线索</h3>
          {room.evidence.map((clue, index) => (
            <p key={index}>{clue}</p>
          ))}
        </>
      )}
      <h3>冒险队伍</h3>
      {room.members.map((m) => (
        <p key={m.user_id}>
          {m.display_name} · {m.character.char_class}
          {m.is_host ? ' · 房主' : ''} · {m.is_online ? '在线' : room.outcome ? '离线' : 'AI 托管'}
        </p>
      ))}
    </>
  )
}

function AiErrors({ room, client }: { room: Playing; client: RoomClient }) {
  if (!room.ai_errors.length) return null
  return (
    <section className="ai-errors" aria-label="AI 请求失败">
      {room.ai_errors.map((err) => (
        <div key={err.request_id}>
          <span>{err.message}</span>
          <button
            className="bare"
            disabled={!client.connected}
            onClick={() => void client.retry(err.request_id)}
          >
            重试
          </button>
        </div>
      ))}
    </section>
  )
}

export function GameScreen({
  room,
  client,
  onPause,
  onClose,
}: {
  room: Playing
  client: RoomClient
  onPause: () => void
  onClose: () => void
}) {
  const [tab, setTab] = useState<Tab>('附近')
  const [selected, setSelected] = useState('')
  const [content, setContent] = useState('')
  const [talkTo, setTalkTo] = useState('')
  const input = useRef<HTMLInputElement>(null)
  const choices = useRef<HTMLElement>(null)
  const { actors, actions, combat, card, actor_id: aid } = room
  const me = actors.find((a) => a.id === aid)
  const visible = [...room.items, ...actors, ...room.map.props]
  const nearby = me ? visible.filter((e) => e.id !== aid && distance(e, me) <= 1) : []
  const target = [...visible, ...room.inventory].find((e) => e.id === selected)
  const options = actions.filter((a) => a.kind !== 'move' && a.kind !== 'end_turn')
  const context = target ? options.filter((a) => aimedAt(a, target.id)) : []
  const say = options.find((a) => a.kind === 'say' && a.target_id === talkTo)
  const current = actors.find((a) => a.id === combat?.current)
  const canPlay = client.connected && !client.animation
  const turnEnd = actions.find((a) => a.kind === 'end_turn')
  const look = actions.find((a) => a.kind === 'look')
  const away = room.members.filter((m) => !m.is_online)
  const section = !me ? '已撤离' : me.x <= 15 ? '大厅' : me.y <= 6 ? '厨房' : '储藏室'
  const combatants = combat?.order.map((id) => actors.find((a) => a.id === id)!)
  const duplicateNames = [...room.items, ...room.inventory, ...room.map.props, ...actors].sort((a, b) =>
    a.id.localeCompare(b.id),
  )

  function show(next: Tab) {
    setTab(next)
    setSelected('')
  }
  function select(id: string) {
    setSelected(id)
    setTab(room.inventory.some((i) => i.id === id) ? '背包' : '附近')
  }
  function interact() {
    const focus = context.length ? target : nearby.length === 1 ? nearby[0] : undefined
    if (focus) {
      select(focus.id)
      const applicable = options.filter((a) => aimedAt(a, focus.id))
      if (applicable.length === 1 && ['open', 'take'].includes(applicable[0].kind)) {
        void client.act(applicable[0])
        return
      }
    } else show('附近')
    requestAnimationFrame(() =>
      choices.current?.querySelector<HTMLButtonElement>('.object,.verbs button')?.focus(),
    )
  }
  useControls(room, client, (key) => {
    if (key === 'KeyE') interact()
    if (key === 'KeyB') show(tab === '背包' ? '附近' : '背包')
    if (key === 'Space' && look) void client.act(look)
    if (key === 'Escape') {
      setTalkTo('')
      show('附近')
    }
  })

  // 相同名称的杯子需要独立可见的标记，保证操作与选中实例对应。
  function mark(entity: Entity) {
    const matches = duplicateNames.filter((o) => o.name === entity.name)
    return matches.length > 1 ? ' 〔' + (matches.findIndex((o) => o.id === entity.id) + 1) + '〕' : ''
  }

  function actionButtons(list: Action[]) {
    return list.map((a) => {
      const what = duplicateNames.find((e) => e.id === a.item_id)
      const whom = duplicateNames.find((e) => e.id === a.target_id)
      return (
        <button
          key={JSON.stringify(a)}
          disabled={!canPlay}
          className={
            a.kind === 'attack' || a.action_id === 'surrender' || a.action_id === 'leave_scene'
              ? 'risk'
              : ''
          }
          onClick={() => {
            if (a.kind === 'say' && a.target_id) {
              setTalkTo(a.target_id)
              input.current?.focus()
            } else void client.act(a)
          }}
        >
          {a.kind === 'pour' && what && whom
            ? '将' + what.name + mark(what) + '倒入' + whom.name + mark(whom)
            : a.label + (what ? mark(what) : '') + (whom ? mark(whom) : '')}
        </button>
      )
    })
  }

  async function send(event: React.FormEvent) {
    event.preventDefault()
    if (!content.trim() || !canPlay || (talkTo && !say)) return
    const ok = say ? await client.act(say, content.trim()) : await client.send(content.trim())
    if (ok) {
      setContent('')
      setTalkTo('')
      input.current?.blur()
    }
  }

  return (
    <main className="game">
      <header className="hud">
        <button className="identity bare" onClick={() => show('角色')}>
          <img width="32" alt="" src="/favicon.svg" />
          <b>{card.name}</b>
          <small>{card.char_class}</small>
        </button>
        <div className="life">
          <span>
            生命 {card.current_hp} / {card.max_hp}
            {card.temporary_hp > 0 && ' +' + card.temporary_hp}
          </span>
          <meter value={card.current_hp} max={card.max_hp} />
        </div>
        <div>护甲 {card.ac}</div>
        <div className="health">{me?.status.join(' · ')}</div>
        <div className="clock">
          巡夜人抵达　<b>{time(720 - room.elapsed)}</b>
        </div>
        <button className="bare" onClick={() => show('角色')} title="查看队伍">
          房间 {room.room_code}　{room.members.length} 人
          {away.length > 0 && !room.outcome && ' · ' + away.length + ' 人托管'}
        </button>
        {room.outcome ? (
          <button onClick={onClose}>返回首页</button>
        ) : (
          <button onClick={onPause} title="保留本局。仍有同伴在线时，AI 会完全自主接管你的角色。">
            暂离
          </button>
        )}
      </header>
      <section className="stage">
        <Board world={room} selected={selected} onSelect={select} />
        {!combat && <div className="place">雪夜酒馆　·　{section}</div>}
        {combat && (
          <section className="battle">
            <strong>第 {combat.round} 轮</strong>
            <div>
              {combatants?.map((a) => (
                <span
                  key={a.id}
                  className={
                    a.id === current?.id ? 'now' : combat.opponents.includes(a.id) ? 'enemy' : ''
                  }
                >
                  {a.name} {combat.initiative[a.id]}
                </span>
              ))}
            </div>
            <div>{current ? current.name + ' 行动' : '视野外的回合'}</div>
            {current?.id === aid && (
              <div>
                移动 {combat.moves} · 行动 {combat.actions}
                {combat.extra_attacks > 0 && ' · 追击 ' + combat.extra_attacks}
              </div>
            )}
            {turnEnd && (
              <button className="gold" onClick={() => void client.act(turnEnd)} disabled={!canPlay}>
                结束回合
              </button>
            )}
          </section>
        )}
        {room.outcome && (
          <section className="panel ending">
            <div className="eyebrow">雪夜酒馆</div>
            <h2>冒险落幕</h2>
            <p>{room.outcome}</p>
            <small>本局用时 {time(room.elapsed)} · 可在见闻中回看经历</small>
            <button className="gold" onClick={onClose}>
              返回首页
            </button>
          </section>
        )}
      </section>
      <nav className="controls">
        <span>
          <kbd>W A S D</kbd>
          {combat ? '逐格移动' : '移动'}
        </span>
        <button className="bare" disabled={!canPlay || !!room.outcome} onClick={interact}>
          <kbd>E</kbd>互动
        </button>
        <button
          className="bare"
          disabled={!look || !canPlay}
          onClick={() => look && void client.act(look)}
        >
          <kbd>空格</kbd>观察
        </button>
        <button className="bare" onClick={() => show('背包')}>
          <kbd>B</kbd>背包
        </button>
        <small>点击地图选择目标</small>
      </nav>
      <aside>
        <nav className="tabs">
          {tabs.map((name) => (
            <button key={name} aria-pressed={tab === name} onClick={() => show(name)}>
              {name}
            </button>
          ))}
        </nav>
        <section className="choices" key={tab + selected} ref={choices}>
          {target ? (
            <>
              <header>
                <h3>
                  {target.name}
                  {mark(target)}
                </h3>
                <button className="bare" onClick={() => setSelected('')}>
                  返回{tab}
                </button>
              </header>
              <p>{info(target)}</p>
              {'x' in target && me && <small>距离 {distance(target, me)} 格</small>}
              <div className="verbs">{actionButtons(context)}</div>
              {!context.length && <small>此刻无法对目标执行动作。</small>}
            </>
          ) : tab === '角色' ? (
            <CharacterSheet room={room} />
          ) : tab === '行动' ? (
            <>
              <h3>可用行动</h3>
              <div className="verbs">{actionButtons(options)}</div>
              {!options.length && <p>当前没有可执行的行动。</p>}
            </>
          ) : (
            <>
              <h3>{tab === '背包' ? '随身物品' : '触手可及'}</h3>
              {(tab === '背包' ? room.inventory : nearby).map((e) => (
                <button key={e.id} className="object" onClick={() => select(e.id)}>
                  {e.name}
                  {mark(e)}
                  {'quantity' in e && e.quantity > 1 ? ' ×' + e.quantity : ''}
                  <small>{info(e)}</small>
                </button>
              ))}
              {tab === '背包' && !room.inventory.length && <p>背包空空如也。</p>}
              {tab === '附近' && !nearby.length && <p>靠近物品和人物，或点击地图查看详情。</p>}
            </>
          )}
        </section>
        <h3 className="log-title">我的见闻</h3>
        <Journal room={room} />
        <AiErrors room={room} client={client} />
        {!room.outcome && (
          <form onSubmit={send} className="prompt">
            {talkTo && (
              <button type="button" className="bare" onClick={() => setTalkTo('')}>
                {say?.label ?? '已无法交谈'} · 取消
              </button>
            )}
            <div>
              <input
                ref={input}
                value={content}
                maxLength={talkTo ? 500 : 2000}
                onChange={(e) => setContent(e.target.value)}
                onKeyDown={(e) => {
                  if (e.code === 'Escape') {
                    setTalkTo('')
                    input.current?.blur()
                  }
                }}
                placeholder={
                  talkTo ? '说些什么…' : room.thinking ? 'AI 正在理解你的意图…' : '我想做点什么…'
                }
                aria-label={talkTo ? '交谈内容' : '自由行动'}
              />
              <button
                className="gold"
                disabled={!canPlay || (!say && room.thinking) || !content.trim() || (!!talkTo && !say)}
              >
                发送
              </button>
            </div>
          </form>
        )}
      </aside>
    </main>
  )
}
