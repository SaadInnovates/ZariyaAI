// The only way the app talks to the backend: Django's /api/v1 (read-only public API; one POST, the assistant).

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

export const API_BASE = '/api/v1'

export async function apiGet<T>(path: string, params: Record<string, string | number | undefined> = {}): Promise<T> {
  const qs = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== '') qs.set(k, String(v))
  return request<T>(`${API_BASE}${path}${qs.size ? `?${qs}` : ''}`, { headers: { Accept: 'application/json' } })
}

export async function apiPost<T>(path: string, body: unknown): Promise<T> {
  return request<T>(`${API_BASE}${path}`, {
    method: 'POST', headers: { Accept: 'application/json', 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  })
}

async function request<T>(url: string, init: RequestInit): Promise<T> {
  let res: Response
  try {
    res = await fetch(url, init)
  } catch {
    throw new ApiError(0, 'Could not reach the Zariya server. Check your connection and try again.')
  }
  if (!res.ok) {
    let detail = res.status === 429 ? 'Too many questions in a short time. Please wait a minute and try again.' : `The server answered ${res.status}.`
    try {
      const body = await res.json()
      if (res.status === 429) { /* keep the plain message */ }
      else if (body && typeof body.detail === 'string') detail = body.detail
      else if (body && typeof body === 'object') detail = Object.values(body).flat().join(' ')
    } catch {
      /* not JSON */
    }
    throw new ApiError(res.status, detail)
  }
  return (await res.json()) as T
}
