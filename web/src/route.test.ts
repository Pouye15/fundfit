import { describe, expect, it } from 'vitest'
import { routeOf } from './route'

describe('routeOf', () => {
  it('shows the home page at the root and on unknown paths', () => {
    expect(routeOf('/')).toBe('home')
    expect(routeOf('/index.html')).toBe('home')
    expect(routeOf('/something-else')).toBe('home')
  })
  it('shows the application at /app, with or without a trailing slash', () => {
    expect(routeOf('/app')).toBe('app')
    expect(routeOf('/app/')).toBe('app')
  })
  it('does not treat a path that only starts with /app as the application', () => {
    expect(routeOf('/application')).toBe('home')
  })
})
