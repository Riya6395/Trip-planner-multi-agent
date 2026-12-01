// Anonymous id so the planner can remember this browser's preferences (origin, diet, interests).
const KEY = 'trip-planner-user-id'
let fallback: string | null = null

export function getUserId(): string {
  try {
    const existing = localStorage.getItem(KEY)
    if (existing) return existing
    const id = crypto.randomUUID()
    localStorage.setItem(KEY, id)
    return id
  } catch {
    // Storage blocked (private mode): keep one id for this page load only.
    fallback ??= crypto.randomUUID()
    return fallback
  }
}
