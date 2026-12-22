export class ApiError extends Error {
  status: number
  fields: { field: string; message: string }[]
  constructor(status: number, message: string, fields: { field: string; message: string }[] = []) {
    super(message)
    this.status = status
    this.fields = fields
  }
}

type Options = { method?: string; body?: unknown; form?: FormData; signal?: AbortSignal }

export async function api<T>(path: string, { method, body, form, signal }: Options = {}): Promise<T> {
  let response: Response
  try {
    response = await fetch(`/api${path}`, {
      method: method ?? (body !== undefined || form ? "POST" : "GET"),
      headers: { "x-lastro": "1", ...(body !== undefined ? { "content-type": "application/json" } : {}) },
      body: form ?? (body !== undefined ? JSON.stringify(body) : undefined),
      credentials: "same-origin",
      signal,
    })
  } catch (error) {
    if (signal?.aborted) throw error
    throw new ApiError(0, "Sem resposta do servidor local. Confira se o Lastro está em execução.")
  }
  if (response.status === 204) return undefined as T
  const text = await response.text()
  let data: unknown
  try {
    data = text ? JSON.parse(text) : null
  } catch {
    throw new ApiError(response.status, `O servidor respondeu de forma inesperada (HTTP ${response.status}).`)
  }
  if (!response.ok) {
    const { detail, fields } = (data ?? {}) as { detail?: string; fields?: { field: string; message: string }[] }
    throw new ApiError(response.status, detail ?? `Falha na requisição (HTTP ${response.status}).`, fields)
  }
  return data as T
}
