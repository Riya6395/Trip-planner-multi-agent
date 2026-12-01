import { render, screen, waitFor } from '@testing-library/react'
import * as maps from '../maps'
import { PLAN } from '../fixtures'
import { MapView } from './MapView'

const withCoords = PLAN.days.map((d, i) => ({
  ...d,
  activities: d.activities.map((a) => ({ ...a, lat: 15.4 + i, lon: 73.8 })),
}))

function fakeMaps() {
  const markers: unknown[] = []
  const fitBounds = vi.fn()
  const api = {
    Map: vi.fn(function () {
      return { fitBounds }
    }),
    LatLngBounds: vi.fn(function () {
      return { extend: vi.fn() }
    }),
    importLibrary: vi.fn(async () => ({
      AdvancedMarkerElement: vi.fn(function (opts: unknown) {
        markers.push(opts)
      }),
      PinElement: vi.fn(function () {
        return {}
      }),
    })),
  }
  return { api: api as unknown as typeof google.maps, markers, fitBounds }
}

afterEach(() => vi.restoreAllMocks())

test('hidden without a Maps key', () => {
  vi.spyOn(maps, 'mapsKey').mockReturnValue(undefined)
  const { container } = render(<MapView days={withCoords} />)
  expect(container).toBeEmptyDOMElement()
})

test('hidden when no place has coordinates', () => {
  vi.spyOn(maps, 'mapsKey').mockReturnValue('k')
  const { container } = render(<MapView days={PLAN.days} />)
  expect(container).toBeEmptyDOMElement()
})

test('puts one numbered pin per located place and fits them in view', async () => {
  const { api, markers, fitBounds } = fakeMaps()
  vi.spyOn(maps, 'mapsKey').mockReturnValue('k')
  const load = vi.spyOn(maps, 'loadGoogleMaps').mockResolvedValue(api)
  render(<MapView days={withCoords} />)
  await waitFor(() => expect(markers).toHaveLength(2))
  expect(load).toHaveBeenCalledWith('k')
  expect(markers.map((m) => (m as { title: string }).title)).toEqual(['Day 1: Goa State Museum', 'Day 2: Baga Beach'])
  expect(fitBounds).toHaveBeenCalled()
  expect(screen.getByText(/2 of 2 places have a known location/)).toBeInTheDocument()
})

test('shows a message when Google Maps fails to load', async () => {
  vi.spyOn(maps, 'mapsKey').mockReturnValue('bad-key')
  vi.spyOn(maps, 'loadGoogleMaps').mockRejectedValue(new Error('Google Maps failed to load'))
  render(<MapView days={withCoords} />)
  expect(await screen.findByText('Map unavailable: Google Maps failed to load')).toBeInTheDocument()
})

test('explains a rejected key instead of showing a broken map', async () => {
  const { api } = fakeMaps()
  vi.spyOn(maps, 'mapsKey').mockReturnValue('k')
  vi.spyOn(maps, 'loadGoogleMaps').mockResolvedValue(api)
  render(<MapView days={withCoords} />)
  window.dispatchEvent(new Event('maps-auth-failure'))
  expect(await screen.findByText(/Google rejected the Maps key/)).toBeInTheDocument()
})
