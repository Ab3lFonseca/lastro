import { useSyncExternalStore } from "react"
import type { Settings } from "./types"

const dark = () => matchMedia("(prefers-color-scheme: dark)")
const listeners = new Set<() => void>()

export function applyTheme(theme: Settings["theme"]) {
  if (theme === "system") {
    localStorage.removeItem("lastro-tema")
    delete document.documentElement.dataset.theme
  } else {
    localStorage.setItem("lastro-tema", theme)
    document.documentElement.dataset.theme = theme
  }
  listeners.forEach((f) => f())
}
const current = () => document.documentElement.dataset.theme ?? (dark().matches ? "dark" : "light")
export const useTheme = () =>
  useSyncExternalStore((f) => {
    listeners.add(f)
    dark().addEventListener("change", f)
    return () => {
      listeners.delete(f)
      dark().removeEventListener("change", f)
    }
  }, current)
