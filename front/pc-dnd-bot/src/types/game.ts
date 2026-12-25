export type DiceType = 'd4' | 'd6' | 'd8' | 'd10' | 'd12' | 'd20'

export type AbilityId =
  | 'strength'
  | 'dexterity'
  | 'constitution'
  | 'intelligence'
  | 'wisdom'
  | 'charisma'

export type CharacterDraft = {
  goal?: string
  race_id: string
  class_id: string
  base_abilities: Record<AbilityId, number>
  racial_bonus_choices: AbilityId[]
}

export type CharacterSummary = {
  id: string
  name: string
  race_id: string
  race: string
  class_id: string
  char_class: string
  level: number
  max_hp: number
  ac: number
  initiative: number
  speed: string
  color: string
}

export type CharacterCreationCatalog = {
  abilities: Array<{ id: AbilityId; name: string }>
  point_buy: {
    budget: number
    minimum: number
    maximum: number
    costs: Record<string, number>
  }
  races: Array<{
    id: string
    name: string
    bonuses: Partial<Record<AbilityId, number>>
    choice_count: number
    choice_excludes?: AbilityId[]
    size: string
    speed: string
    proficiencies: string[]
  }>
  classes: Array<{
    id: string
    name: string
    description: string
    hit_die: number
    primary_abilities: AbilityId[]
    save_proficiencies: AbilityId[]
    armor_proficiencies: string[]
    weapon_proficiencies: string[]
    armor: string
    equipment: string[]
    weapon_name: string
    features: Array<{
      id: string
      name: string
      description: string
      unlock_level: number
    }>
    color: string
  }>
}

export type MemberView = {
  user_id: string
  display_name: string
  character_id: string
  character: CharacterSummary
  is_host: boolean
  is_online: boolean
}

export type RoomLobbyView = {
  room_code: string
  phase: 'lobby' | 'exploring' | 'combat' | 'finished'
  revision: number
  max_players: number
  members: MemberView[]
}

export type RoomCredential = {
  roomCode: string
  accessToken: string
  member: MemberView
}

export type RoomAuthResponse = {
  access_token: string
  member: MemberView
  room: RoomLobbyView
}

export type Roll = { roll_request_id: string; purpose: string; expression: string }
export type DiceRollResult = Roll & {
  rolls: number[]
  modifier: number
  total: number
}

export type RollAnimation = {
  key: string
  diceType: DiceType
  expression: string
  phase: 'ready' | 'rolling'
  prompt: string
  result?: DiceRollResult
}

export type Position = { x: number; y: number }
export type Direction = 'up' | 'down' | 'left' | 'right'
export type Entity = { id: string; name: string }
export type Actor = Entity &
  Position & {
    hp: number
    max_hp: number
    ac: number
    kind: 'player' | 'npc'
    status: string[]
    color: string
  }

export type Item = Entity & {
  kind: 'cup' | 'jug' | 'potion' | 'vial' | 'antidote'
  quantity: number
  description: string
}

export type Prop = Entity &
  Position & {
    kind: 'door' | 'exit' | 'hearth' | 'counter' | 'table' | 'sink' | 'chest' | 'barrel' | 'shelf'
    description: string
    open?: boolean
  }

export type Action = {
  kind:
    | 'move'
    | 'look'
    | 'search'
    | 'open'
    | 'close'
    | 'take'
    | 'drop'
    | 'give'
    | 'pour'
    | 'drink'
    | 'say'
    | 'use'
    | 'attack'
    | 'wait'
    | 'end_turn'
  label: string
  target_id?: string
  target_ids?: string[]
  item_id?: string
  action_id?: string
  quantity?: number
  direction?: Direction
}

export type Receipt = {
  command_id: string
  status: 'resolved' | 'roll_required' | 'rejected'
  reason?: string
  dice?: DiceRollResult
}

export type World = {
  actor_id: string
  elapsed: number
  outcome: string | null
  card: Record<AbilityId, number> & {
    current_hp: number
    max_hp: number
    ac: number
    temporary_hp: number
    name: string
    race: string
    char_class: string
    level: number
    equipment: string[]
    skills: { skill_id: string; name: string; cooldown_left: number; charges: number | null }[]
  }
  actors: Actor[]
  items: (Item & Position)[]
  inventory: Item[]
  events: { id: string; text: string; elapsed: number }[]
  evidence: string[]
  actions: Action[]
  map: { tiles: string[]; props: Prop[]; visible: [number, number][] }
  roll: Roll | null
  combat: {
    current: string | null
    turn_id: string
    round: number
    moves: number
    actions: number
    extra_attacks: number
    order: string[]
    initiative: Record<string, number>
    opponents: string[]
  } | null
}

type PrivateRoom = RoomLobbyView & {
  user_id: string
  ai_errors: { request_id: string; message: string }[]
  thinking: boolean
  narrations: { event_id: string; text: string }[]
}

export type Playing = PrivateRoom & World & { phase: 'exploring' | 'combat' | 'finished' }
export type Snapshot = (PrivateRoom & { phase: 'lobby' }) | Playing

export type RoomEvent =
  | { type: 'world_view' | 'room_updated'; payload: Snapshot }
  | { type: 'action_result'; payload: Receipt }
  | {
      type: 'position_frame'
      payload: { tick: number; revision: number; seq: number; positions: (Position & { id: string })[] }
    }
