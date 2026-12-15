import { useSyncExternalStore } from 'react'

/** The page has two screens: the home page at `/` and the application at `/app`. */
export type Route = 'home' | 'app'

const EVENT = 'fundfit:navigate'

export function routeOf(pathname: string): Route {
  return pathname.replace(/\/+$/, '') === '/app' ? 'app' : 'home'
}

function subscribe(onChange: () => void) {
  window.addEventListener('popstate', onChange)
  window.addEventListener(EVENT, onChange)
  return () => {
    window.removeEventListener('popstate', onChange)
    window.removeEventListener(EVENT, onChange)
  }
}

export function useRoute(): Route {
  return useSyncExternalStore(
    subscribe,
    () => routeOf(window.location.pathname),
    () => 'home',
  )
}

/** Client-side navigation without a library: the server returns the same page for both paths. */
export function navigate(to: string) {
  window.history.pushState(null, '', to)
  window.dispatchEvent(new Event(EVENT))
  window.scrollTo(0, 0)
}

/** True when the address asks for the fictional example to start by itself (`/app?example`). */
export function wantsExample(): boolean {
  return new URLSearchParams(window.location.search).has('example')
}

export function clearExampleFlag() {
  window.history.replaceState(null, '', '/app')
}
