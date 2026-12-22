import { useMutation, useQueryClient } from "@tanstack/react-query"
import { useNavigate } from "@tanstack/react-router"
import { useState, type FormEvent, type ReactNode } from "react"
import { Button, ErrorMessage, Field, Input } from "@/components/ui"
import { api } from "@/lib/api"
import { authKey } from "@/lib/queries"

function Frame({ title, lead, children }: { title: string; lead: string; children: ReactNode }) {
  return (
    <main className="grid min-h-dvh lg:grid-cols-2">
      {/* O nome do produto, desenhado: casco, peso embaixo e linha d'água. */}
      <div className="relative hidden overflow-hidden bg-[#10263b] lg:block" aria-hidden>
        <svg viewBox="0 0 600 800" preserveAspectRatio="xMidYMid slice" className="size-full">
          <rect y="430" width="600" height="370" fill="#0a5f78" />
          <path d="M70 300H530L478 600Q470 640 430 640H170Q130 640 122 600Z" fill="#e9eef0" />
          <path d="M94 430H506L478 600Q470 640 430 640H170Q130 640 122 600Z" fill="#b9382b" />
          <path d="M150 560H450L441 604Q438 616 424 616H176Q162 616 159 604Z" fill="#10263b" />
          <path d="M0 430H600" stroke="#5cc0d3" strokeWidth="6" />
          {[320, 350, 380, 410, 450, 480, 510, 540].map((y, i) => <path key={y} d={`M292 ${y}H${i % 2 ? 308 : 320}`} stroke={y < 430 ? "#10263b" : "#e9eef0"} strokeWidth="4" />)}
        </svg>
      </div>
      <div className="flex items-center justify-center p-6">
        <div className="w-full max-w-md">
          <p className="mb-8 flex items-center gap-2.5 text-lg font-bold"><img src="/icone.svg" alt="" className="size-7" /> Lastro</p>
          <h1 className="text-3xl">{title}</h1>
          <p className="mt-2 mb-6 text-tinta-2">{lead}</p>
          {children}
        </div>
      </div>
    </main>
  )
}

export function Login() {
  const client = useQueryClient()
  const navigate = useNavigate()
  const [password, setPassword] = useState("")
  const login = useMutation({
    mutationFn: () => api("/auth/login", { body: { password } }),
    onSuccess: async () => {
      await client.resetQueries({ queryKey: authKey })
      const from = new URLSearchParams(location.search).get("de")
      // Só caminhos internos: impede usar a tela de entrada para redirecionar a outro site.
      await navigate({ to: from && /^\/(?![/\\])/.test(from) ? from : "/" })
    },
  })
  const submit = (e: FormEvent) => { e.preventDefault(); login.mutate() }
  return (
    <Frame title="Entrar" lead="Seus dados ficam neste computador.">
      <form onSubmit={submit} className="space-y-4">
        <Field label="Senha"><Input type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} /></Field>
        <ErrorMessage error={login.error} />
        <Button type="submit" variant="primary" busy={login.isPending} className="w-full">Entrar</Button>
        <p className="text-sm text-tinta-2">Esqueceu a senha? No computador do Lastro, execute <code>lastro reset-password</code>.</p>
      </form>
    </Frame>
  )
}

export function Setup() {
  const client = useQueryClient()
  const navigate = useNavigate()
  const [name, setName] = useState("")
  const [password, setPassword] = useState("")
  const [repeat, setRepeat] = useState("")
  const create = useMutation({
    mutationFn: () => api("/auth/setup", { body: { name, password } }),
    onSuccess: async () => { await client.resetQueries({ queryKey: authKey }); await navigate({ to: "/boas-vindas" }) },
  })
  const different = repeat !== "" && repeat !== password
  return (
    <Frame title="Criar seu acesso" lead="O Lastro tem um único usuário e guarda tudo neste computador. Não pedimos CPF, senha de banco nem de corretora.">
      <form onSubmit={(e) => { e.preventDefault(); if (!different) create.mutate() }} className="space-y-4">
        <Field label="Como quer ser chamado"><Input required maxLength={60} autoComplete="name" value={name} onChange={(e) => setName(e.target.value)} /></Field>
        <Field label="Senha" hint="Pelo menos 12 caracteres. Uma frase funciona bem."><Input type="password" required minLength={12} autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} /></Field>
        <Field label="Repita a senha" error={different ? "As senhas são diferentes." : null}><Input type="password" required autoComplete="new-password" value={repeat} onChange={(e) => setRepeat(e.target.value)} /></Field>
        <ErrorMessage error={create.error} />
        <Button type="submit" variant="primary" busy={create.isPending} className="w-full">Criar acesso</Button>
      </form>
    </Frame>
  )
}
