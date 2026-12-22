import { MutationCache, QueryCache, QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { RouterProvider } from "@tanstack/react-router"
import { StrictMode } from "react"
import { createRoot } from "react-dom/client"
import "./estilo.css"
import { ApiError } from "./lib/api"
import { authKey } from "./lib/queries"
import { makeRouter } from "./router"

function onError(error: unknown) {
  // Sessão vencida em qualquer chamada leva de volta à entrada.
  if (error instanceof ApiError && error.status === 401 && !location.pathname.startsWith("/entrar")) {
    client.removeQueries({ queryKey: authKey })
    void router.invalidate()
  }
}
const client = new QueryClient({
  queryCache: new QueryCache({ onError }),
  mutationCache: new MutationCache({ onError }),
  defaultOptions: { queries: { staleTime: 30_000, retry: (n, e) => n < 1 && !(e instanceof ApiError && e.status >= 400 && e.status < 500) } },
})
const router = makeRouter(client)

createRoot(document.getElementById("raiz")!).render(
  <StrictMode>
    <QueryClientProvider client={client}>
      <RouterProvider router={router} />
    </QueryClientProvider>
  </StrictMode>,
)
