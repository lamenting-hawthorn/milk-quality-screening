import { defineConfig } from 'vitest/config'

// Build tests run a real `vite build`, so they use a node environment and a long timeout.
// Run them with `npm run test:build`. The main `npm test` skips this folder.
export default defineConfig({
  test: {
    include: ['build-tests/**/*.test.ts'],
    environment: 'node',
    testTimeout: 120_000,
    hookTimeout: 120_000,
    fileParallelism: false,
  },
})
