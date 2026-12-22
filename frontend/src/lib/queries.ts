import { useQuery, useQueryClient } from "@tanstack/react-query"
import { api } from "./api"
import type { AuthStatus } from "./types"

export const authKey = ["auth"] as const
export const authOptions = { queryKey: authKey, queryFn: () => api<AuthStatus>("/auth/status"), staleTime: 60_000 }

/** Consulta cuja chave é o próprio caminho da API. */
export function useApi<T>(path: string, options: { enabled?: boolean; refetchInterval?: number | false | ((data: T | undefined) => number | false); keep?: boolean } = {}) {
  const { refetchInterval, keep, enabled } = options
  return useQuery<T>({
    queryKey: ["api", path],
    queryFn: ({ signal }) => api<T>(path, { signal }),
    enabled,
    refetchInterval: typeof refetchInterval === "function" ? (q) => refetchInterval(q.state.data) : refetchInterval,
    placeholderData: keep ? (previous) => previous : undefined,
  })
}
/** Depois de gravar, tudo que deriva do banco pode ter mudado; o servidor é local, então recarregar é barato. */
export function useRefresh() {
  const client = useQueryClient()
  return () => client.invalidateQueries({ queryKey: ["api"] })
}
