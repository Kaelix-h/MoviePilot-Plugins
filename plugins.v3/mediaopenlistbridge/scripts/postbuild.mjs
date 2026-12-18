import { readdir, rm, stat, utimes } from 'node:fs/promises'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const pluginRoot = dirname(dirname(fileURLToPath(import.meta.url)))
const distDir = join(pluginRoot, 'dist')
const assetsDir = join(distDir, 'assets')

async function removeIfExists(path) {
  await rm(path, { force: true, recursive: true })
}

await removeIfExists(join(distDir, 'index.html'))
await removeIfExists(join(assetsDir, 'index.html'))

for (const name of await readdir(assetsDir)) {
  if (name.startsWith('__federation_shared_vuetify') || name.startsWith('__federation_shared_mdi')) {
    throw new Error(`检测到不应发布的 Vuetify/MDI 共享样式：${name}`)
  }
}

const requiredEntry = join(assetsDir, 'remoteEntry.js')
await stat(requiredEntry)

// V3 本地插件热重载由 Python 文件监听触发；触碰入口文件以同步新的远程组件产物。
const initFile = join(pluginRoot, '__init__.py')
const now = new Date()
await utimes(initFile, now, now)
