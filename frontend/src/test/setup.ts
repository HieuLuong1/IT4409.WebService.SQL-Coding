import '@testing-library/jest-dom/vitest'

// Popup positioning uses ResizeObserver, which jsdom does not provide.
class TestResizeObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}
globalThis.ResizeObserver = TestResizeObserver
