import '@testing-library/jest-dom/vitest'
import { cleanup, configure } from '@testing-library/react'
import { afterEach, vi } from 'vitest'

// The first screen loads code on demand. Give async queries more time on a slow machine.
configure({ asyncUtilTimeout: 5000 })

afterEach(() => {
  cleanup()
  sessionStorage.clear()
  localStorage.clear()
})

// jsdom has no matchMedia, ResizeObserver or scrollIntoView. Provide small stand-ins.
if (!window.matchMedia) {
  window.matchMedia = ((query: string) => ({
    matches: false,
    media: query,
    onchange: null,
    addEventListener: () => {},
    removeEventListener: () => {},
    addListener: () => {},
    removeListener: () => {},
    dispatchEvent: () => false,
  })) as unknown as typeof window.matchMedia
}
class StubResizeObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}
vi.stubGlobal('ResizeObserver', StubResizeObserver)
Element.prototype.scrollIntoView = () => {}

// jsdom has no canvas. Return null so the dots wrapper shows its static fallback.
HTMLCanvasElement.prototype.getContext = (() => null) as unknown as typeof HTMLCanvasElement.prototype.getContext

// jsdom has no Web Animations API. The toast countdown calls element.animate.
if (!Element.prototype.animate) {
  Element.prototype.animate = (() => ({ cancel() {}, finish() {}, pause() {}, play() {}, finished: Promise.resolve(), onfinish: null, addEventListener() {}, removeEventListener() {} })) as unknown as typeof Element.prototype.animate
}

// The Hairline figures watch their visibility. jsdom has no IntersectionObserver.
class StubIntersectionObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
  takeRecords() { return [] }
}
vi.stubGlobal('IntersectionObserver', StubIntersectionObserver)
