import type {
  Action,
  CharacterCreationCatalog,
  CharacterDraft,
  Receipt,
  RoomAuthResponse,
  RoomCredential,
  RoomLobbyView,
  Snapshot,
} from '../types/game'

const base = import.meta.env.VITE_API_BASE_URL ?? ''
const rooms = '/api/rooms'

export class ApiError extends Error {
  status: number

  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

async function request<T>(path: string, body?: unknown, token?: string): Promise<T> {
  const headers = new Headers()
  if (token) headers.set('Authorization', 'Bearer ' + token)
  if (body !== undefined) headers.set('Content-Type', 'application/json')
  const response = await fetch(base + rooms + path, {
    method: body === undefined ? 'GET' : 'POST',
    body: JSON.stringify(body),
    headers,
  })
  if (!response.ok) {
    const { detail } = response.headers.get('Content-Type')?.includes('application/json')
      ? await response.json()
      : {}
    const reason = typeof detail === 'string' ? detail : (detail?.message ?? detail?.[0]?.msg)
    throw new ApiError(response.status, reason ?? '请求失败（' + response.status + '）')
  }
  if (response.status === 204) return undefined as T
  return response.json() as Promise<T>
}

export const characterOptions = () => request<CharacterCreationCatalog>('/character-options')
export const getLobby = (code: string) => request<RoomLobbyView>('/' + code + '/lobby')
export const enterRoom = (display_name: string, character: CharacterDraft, code?: string) =>
  request<RoomAuthResponse>(code ? '/' + code + '/join' : '', { display_name, character })

function commandId() {
  return Array.from(crypto.getRandomValues(new Uint32Array(4)), (x) => x.toString(16)).join('-')
}

export function roomApi({ roomCode, accessToken }: RoomCredential) {
  const url = new URL(base || location.origin, location.origin)
  url.protocol = url.protocol === 'https:' ? 'wss:' : 'ws:'
  url.pathname = '/ws/rooms/' + roomCode
  url.search = ''
  const send = <T>(path: string, body?: unknown) => request<T>('/' + roomCode + path, body, accessToken)
  return {
    socket: url.href,
    read: () => send<Snapshot>(''),
    start: () => send<Snapshot>('/start', {}),
    leave: () => send<void>('/leave', {}),
    retry: (request_id: string) => send('/retry', { request_id }),
    message: (content: string) => send('/messages', { content, command_id: commandId() }),
    action: ({ label: _label, ...action }: Action, turn_id?: string, text?: string) =>
      send<Receipt>('/actions', { ...action, command_id: commandId(), turn_id, text }),
    roll: (roll_request_id: string) => send<Receipt>('/interactions/roll', { roll_request_id }),
  }
}
