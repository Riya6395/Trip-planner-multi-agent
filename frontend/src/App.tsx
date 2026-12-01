import { useEffect, useState } from 'react'

type Health = { status: string; db: string }

export default function App() {
  const [health, setHealth] = useState<Health | null>(null)
  const [error, setError] = useState(false)

  useEffect(() => {
    fetch('/api/health')
      .then((r) => r.json())
      .then(setHealth)
      .catch(() => setError(true))
  }, [])

  return (
    <main>
      <h1>Trip Planner — Multi-Agent</h1>
      {error && <p>Backend: unreachable</p>}
      {health && (
        <p>
          Backend: {health.status} · Database: {health.db}
        </p>
      )}
      {!health && !error && <p>Checking backend…</p>}
    </main>
  )
}
