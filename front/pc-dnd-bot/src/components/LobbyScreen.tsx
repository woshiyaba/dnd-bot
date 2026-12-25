import { useEffect, useState } from 'react'
import { characterOptions, enterRoom, getLobby } from '../api/client'
import type { AbilityId, CharacterCreationCatalog, RoomAuthResponse } from '../types/game'

const priority: Record<string, AbilityId[]> = {
  fighter: ['strength', 'constitution', 'dexterity', 'wisdom', 'charisma', 'intelligence'],
  bard: ['charisma', 'dexterity', 'constitution', 'wisdom', 'intelligence', 'strength'],
  barbarian: ['strength', 'constitution', 'dexterity', 'wisdom', 'charisma', 'intelligence'],
  cleric: ['wisdom', 'constitution', 'dexterity', 'strength', 'charisma', 'intelligence'],
  paladin: ['strength', 'charisma', 'constitution', 'dexterity', 'wisdom', 'intelligence'],
}

function recommended(id: string) {
  return Object.fromEntries(priority[id].map((key, i) => [key, [15, 14, 13, 12, 10, 8][i]])) as Record<
    AbilityId,
    number
  >
}

export function LobbyScreen({
  mode,
  onBack,
  onAuthenticated,
}: {
  mode: 'create' | 'join'
  onBack: () => void
  onAuthenticated: (response: RoomAuthResponse) => void
}) {
  const [catalog, setCatalog] = useState<CharacterCreationCatalog>()
  const [error, setError] = useState('')
  const [displayName, setName] = useState('')
  const [goal, setGoal] = useState('')
  const [roomCode, setCode] = useState('')
  const [raceId, setRace] = useState('human')
  const [classId, setClass] = useState('fighter')
  const [abilities, setAbilities] = useState(() => recommended('fighter'))
  const [choices, setChoices] = useState<AbilityId[]>([])
  const [submitting, setSubmitting] = useState(false)

  useEffect(() => {
    void characterOptions()
      .then(setCatalog)
      .catch(() => setError('无法获取角色规则，请检查游戏服务是否启动。'))
  }, [])

  const joining = mode === 'join'
  const race = catalog?.races.find((r) => r.id === raceId)
  const role = catalog?.classes.find((c) => c.id === classId)
  const rules = catalog?.point_buy
  if (!catalog || !race || !role || !rules)
    return (
      <section className="panel small">
        <p>{error || '正在翻开角色册…'}</p>
        <button onClick={onBack}>返回首页</button>
      </section>
    )
  const remaining =
    rules.budget - catalog.abilities.reduce((total, { id }) => total + rules.costs[abilities[id]], 0)
  const canSubmit =
    !submitting &&
    remaining === 0 &&
    choices.length === race.choice_count &&
    !!displayName.trim() &&
    (!joining || roomCode.length === 6)

  async function submit(event: React.FormEvent) {
    event.preventDefault()
    if (!canSubmit) return
    setSubmitting(true)
    setError('')
    try {
      if (joining) {
        const lobby = await getLobby(roomCode)
        if (lobby.phase !== 'lobby') throw new Error('这场冒险已经开始。')
        if (lobby.members.length >= lobby.max_players) throw new Error('房间已满。')
      }
      onAuthenticated(
        await enterRoom(
          displayName.trim(),
          {
            race_id: raceId,
            class_id: classId,
            base_abilities: abilities,
            racial_bonus_choices: choices,
            goal: goal.trim() || undefined,
          },
          joining ? roomCode : undefined,
        ),
      )
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : '进入酒馆失败。')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <section className="panel builder">
      <header>
        <h2>{joining ? '加入房间' : '创建房间'}</h2>
        <button className="bare" disabled={submitting} onClick={onBack}>
          ← 返回首页
        </button>
      </header>
      <form onSubmit={submit}>
        <div className="fields">
          {joining && (
            <label>
              房间码
              <input
                value={roomCode}
                maxLength={6}
                autoFocus
                required
                onChange={(e) => setCode(e.target.value.toUpperCase().replace(/[^A-Z0-9]/g, ''))}
                placeholder="输入 6 位房间码"
              />
            </label>
          )}
          <label>
            角色名
            <input
              autoFocus={!joining}
              value={displayName}
              onChange={(e) => setName(e.target.value)}
              required
              maxLength={24}
              placeholder="同伴们如何称呼你？"
            />
          </label>
        </div>
        <label>
          性格与目标 <small>选填 · 掉线后 AI 会参考这句话</small>
          <input
            value={goal}
            onChange={(e) => setGoal(e.target.value)}
            maxLength={240}
            placeholder="例如，我是个谨慎的护卫，想让所有人平安离开。"
          />
        </label>
        <div className="fields">
          <label>
            种族
            <select
              value={raceId}
              onChange={(e) => {
                setRace(e.target.value)
                setChoices([])
              }}
            >
              {catalog.races.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.name}
                </option>
              ))}
            </select>
          </label>
          <label>
            职业
            <select
              value={classId}
              onChange={(e) => {
                setClass(e.target.value)
                setAbilities(recommended(e.target.value))
              }}
            >
              {catalog.classes.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
          </label>
        </div>
        <div className="role" style={{ borderLeftColor: role.color }}>
          <b>{role.description}</b>
          <p>
            {race.speed} 移速 · d{role.hit_die} 生命骰 · {role.weapon_name} · {role.armor}
          </p>
          <small>
            {role.features
              .filter((f) => f.unlock_level === 1)
              .map((f) => f.name)
              .join('、')}
          </small>
        </div>
        <header>
          <b>
            属性　
            <small>
              剩余 {remaining} / {rules.budget} 点
            </small>
          </b>
          <button className="bare" type="button" onClick={() => setAbilities(recommended(classId))}>
            重置推荐值
          </button>
        </header>
        {race.choice_count > 0 && <small>勾选 {race.choice_count} 项额外种族加值，每项 +1。</small>}
        <div className="attributes">
          {catalog.abilities.map(({ id, name }) => {
            const score = abilities[id]
            const bonus = (race.bonuses[id] ?? 0) + Number(choices.includes(id))
            const selectable = race.choice_count > 0 && !race.choice_excludes?.includes(id)
            return (
              <div key={id}>
                <label>
                  {selectable && (
                    <input
                      type="checkbox"
                      aria-label={name + '种族加值'}
                      checked={choices.includes(id)}
                      disabled={!choices.includes(id) && choices.length === race.choice_count}
                      onChange={(e) =>
                        setChoices(e.target.checked ? [...choices, id] : choices.filter((a) => a !== id))
                      }
                    />
                  )}
                  {name} <small>{bonus > 0 ? '+' + bonus : ''}</small>
                </label>
                <span>
                  <button
                    type="button"
                    aria-label={'减少' + name}
                    disabled={score <= rules.minimum}
                    onClick={() => setAbilities({ ...abilities, [id]: score - 1 })}
                  >
                    −
                  </button>
                  <b>{score + bonus}</b>
                  <button
                    type="button"
                    aria-label={'增加' + name}
                    disabled={
                      score >= rules.maximum || rules.costs[score + 1] - rules.costs[score] > remaining
                    }
                    onClick={() => setAbilities({ ...abilities, [id]: score + 1 })}
                  >
                    +
                  </button>
                </span>
              </div>
            )
          })}
        </div>
        <small>数值已计入种族加值。请用完所有点数。</small>
        {error && <p role="alert">{error}</p>}
        <button className="gold" disabled={!canSubmit}>
          {submitting ? '正在进入…' : joining ? '加入队伍' : '创建并进入房间'}
        </button>
      </form>
    </section>
  )
}
