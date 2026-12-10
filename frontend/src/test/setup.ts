class TestResizeObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}

Object.defineProperty(globalThis, 'ResizeObserver', {
  configurable: true,
  value: TestResizeObserver,
});

const testStorage = new Map<string, string>();

Object.defineProperty(globalThis, 'localStorage', {
  configurable: true,
  value: {
    getItem: (key: string) => testStorage.get(key) ?? null,
    setItem: (key: string, value: string) => testStorage.set(key, String(value)),
    removeItem: (key: string) => testStorage.delete(key),
    clear: () => testStorage.clear(),
    key: (index: number) => Array.from(testStorage.keys())[index] ?? null,
    get length() {
      return testStorage.size;
    },
  },
});
