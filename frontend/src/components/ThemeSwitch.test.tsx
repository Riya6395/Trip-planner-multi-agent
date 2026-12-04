import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { ThemeSwitch } from './ThemeSwitch'

afterEach(() => {
  localStorage.clear()
  delete document.documentElement.dataset.theme
})

test('starts on System with three labelled options', () => {
  render(<ThemeSwitch />)
  expect(screen.getByRole('radiogroup', { name: 'Appearance' })).toBeInTheDocument()
  expect(screen.getAllByRole('radio').map((r) => r.getAttribute('aria-label'))).toEqual(['System', 'Light', 'Dark'])
  expect(screen.getByRole('radio', { name: 'System' })).toHaveAttribute('aria-checked', 'true')
})

test('choosing Light and then Dark switches the page and marks the choice', async () => {
  render(<ThemeSwitch />)
  await userEvent.click(screen.getByRole('radio', { name: 'Light' }))
  expect(document.documentElement.dataset.theme).toBe('light')
  expect(screen.getByRole('radio', { name: 'Light' })).toHaveAttribute('aria-checked', 'true')
  await userEvent.click(screen.getByRole('radio', { name: 'Dark' }))
  expect(document.documentElement.dataset.theme).toBe('dark')
  expect(screen.getByRole('radio', { name: 'Light' })).toHaveAttribute('aria-checked', 'false')
})

test('a saved choice is shown on load', () => {
  localStorage.setItem('trip-planner-theme', 'dark')
  render(<ThemeSwitch />)
  expect(screen.getByRole('radio', { name: 'Dark' })).toHaveAttribute('aria-checked', 'true')
})

test('picking System again clears the saved choice', async () => {
  localStorage.setItem('trip-planner-theme', 'light')
  render(<ThemeSwitch />)
  await userEvent.click(screen.getByRole('radio', { name: 'System' }))
  expect(localStorage.getItem('trip-planner-theme')).toBeNull()
})
