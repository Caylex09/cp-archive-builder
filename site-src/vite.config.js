import { execFileSync } from 'node:child_process'
import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

function builderCommit() {
  try {
    const sha = process.env.GITHUB_SHA || execFileSync('git', ['rev-parse', 'HEAD'], {
      encoding: 'utf8', stdio: ['ignore', 'pipe', 'ignore'],
    }).trim()
    return /^[0-9a-f]{40}$/.test(sha) ? sha : ''
  } catch {
    return '' // Allow builds from a source archive without Git metadata.
  }
}

export default defineConfig({
  plugins: [vue()],
  define: { __BUILDER_COMMIT__: JSON.stringify(builderCommit()) },
})
