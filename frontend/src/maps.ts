// Loads the Google Maps JavaScript API once (the only Google API the key is allowed to call).
let loading: Promise<typeof google.maps> | null = null

export function loadGoogleMaps(key: string): Promise<typeof google.maps> {
  loading ??= new Promise((resolve, reject) => {
    const callback = '__tripPlannerMapsReady'
    const w = window as unknown as Record<string, () => void>
    w[callback] = () => resolve(google.maps)
    // Google calls this when the key is rejected (API not enabled, referrer not allowed, billing...).
    w.gm_authFailure = () => {
      loading = null
      window.dispatchEvent(new Event('maps-auth-failure'))
    }
    const script = document.createElement('script')
    script.src = `https://maps.googleapis.com/maps/api/js?key=${encodeURIComponent(key)}&loading=async&callback=${callback}`
    script.async = true
    script.onerror = () => {
      loading = null
      reject(new Error('Google Maps failed to load'))
    }
    document.head.append(script)
  })
  return loading
}

export const mapsKey = () => import.meta.env.GOOGLE_MAPS_API_KEY
