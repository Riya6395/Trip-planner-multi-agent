import { act, renderHook } from '@testing-library/react'
import { applyTheme, getChoice, resolve, setChoice, useTheme } from './theme'

function mockSystem(dark: boolean) {
  vi.stubGlobal('matchMedia', (q: string) => ({ matches: dark && q.includes('dark'), addEventListener: vi.fn() }))
}

afterEach(() => {
  localStorage.clear()
  vi.unstubAllGlobals()
  delete document.documentElement.dataset.theme
})

test('defaults to the system appearance', () => {
  mockSystem(false)
  expect(getChoice()).toBe('system')
  applyTheme()
  expect(document.documentElement.dataset.theme).toBe('light')
  mockSystem(true)
  expect(resolve('system')).toBe('dark')
})

test('a pinned choice wins over the system and is remembered', () => {
  mockSystem(true)
  setChoice('light')
  expect(document.documentElement.dataset.theme).toBe('light')
  expect(getChoice()).toBe('light')
  setChoice('system') // back to following the system, nothing stored
  expect(localStorage.getItem('trip-planner-theme')).toBeNull()
  expect(document.documentElement.dataset.theme).toBe('dark')
})

test('junk in storage, or storage blocked, falls back to system', () => {
  localStorage.setItem('trip-planner-theme', 'purple')
  expect(getChoice()).toBe('system')
  vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => {
    throw new Error('blocked')
  })
  expect(getChoice()).toBe('system')
  vi.restoreAllMocks()
})

test('useTheme re-renders when the theme changes', () => {
  mockSystem(true)
  applyTheme()
  const { result } = renderHook(() => useTheme())
  expect(result.current).toEqual({ choice: 'system', theme: 'dark' })
  act(() => setChoice('light'))
  expect(result.current).toEqual({ choice: 'light', theme: 'light' })
})
