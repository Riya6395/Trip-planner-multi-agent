import { useEffect, useRef, useState } from 'react'
import { pinsFor } from '../format'
import { loadGoogleMaps, mapsKey } from '../maps'
import { useTheme } from '../theme'
import type { DayPlan } from '../types'

/** Each day's places as numbered pins. Hidden when there is no Maps key or no coordinates. */
export function MapView({ days }: { days: DayPlan[] }) {
  const el = useRef<HTMLDivElement>(null)
  const [error, setError] = useState<string | null>(null)
  const key = mapsKey()
  const { theme } = useTheme()
  const pins = pinsFor(days)

  useEffect(() => {
    const onAuthFailure = () =>
      setError('Google rejected the Maps key. Enable "Maps JavaScript API" for it in Google Cloud.')
    window.addEventListener('maps-auth-failure', onAuthFailure)
    return () => window.removeEventListener('maps-auth-failure', onAuthFailure)
  }, [])

  useEffect(() => {
    if (!key || !pins.length || !el.current) return
    let cancelled = false
    loadGoogleMaps(key)
      .then(async (maps) => {
        if (cancelled || !el.current) return
        const { AdvancedMarkerElement, PinElement } = (await maps.importLibrary('marker')) as google.maps.MarkerLibrary
        const map = new maps.Map(el.current, {
          mapId: 'DEMO_MAP_ID',
          disableDefaultUI: true,
          zoomControl: true,
          colorScheme: theme === 'dark' ? 'DARK' : 'LIGHT',
        })
        const bounds = new maps.LatLngBounds()
        for (const p of pins) {
          const pin = new PinElement({ glyphText: String(p.day), background: '#4f46e5', borderColor: '#312e81', glyphColor: '#fff' })
          new AdvancedMarkerElement({ map, position: { lat: p.lat, lng: p.lon }, title: `Day ${p.day}: ${p.name}`, content: pin })
          bounds.extend({ lat: p.lat, lng: p.lon })
        }
        map.fitBounds(bounds, 40)
      })
      .catch((e: Error) => setError(e.message))
    return () => {
      cancelled = true
    }
  }, [key, theme, JSON.stringify(pins)]) // eslint-disable-line react-hooks/exhaustive-deps

  if (!key || !pins.length) return null
  return (
    <section className="overflow-hidden rounded-xl border border-line bg-card">
      {error ? (
        <p className="p-4 text-sm text-ink-2">Map unavailable: {error}</p>
      ) : (
        <div ref={el} className="h-72 w-full" role="region" aria-label="Map of planned places" />
      )}
      <p className="px-4 py-2 text-[13px] text-ink-3">
        Pins show the day number. {pins.length} of {days.reduce((n, d) => n + d.activities.length, 0)} places have a
        known location.
      </p>
    </section>
  )
}
