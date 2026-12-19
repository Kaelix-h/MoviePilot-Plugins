<script setup>
import { inject, onMounted, reactive, ref } from 'vue'

const props = defineProps({
  initialConfig: { type: Object, default: () => ({}) },
  config: { type: Object, default: () => ({}) },
  api: { type: Object, default: () => ({}) },
  pluginId: { type: String, default: '' },
  sourcePluginId: { type: String, default: '' },
})

const emit = defineEmits(['save', 'close', 'switch', 'action'])
const hostToast = inject('moviepilot:toast', null)
const hostConfirm = inject('moviepilot:confirm', null)

const overwriteOptions = [
  { title: '跳过已存在文件', value: 'skip' },
  { title: '覆盖已存在文件', value: 'overwrite' },
  { title: '自动重命名', value: 'rename' },
]

const fallbackStorage = [{ id: '', name: '未发现 OpenList 兼容存储', type: '', configured: false }]
const storageItems = ref(fallbackStorage)
const expandedRules = ref([])
const loadingStorages = ref(false)
const showWebhook = ref(false)
const localError = ref('')
const verifyingRemote = ref(false)

const effectivePluginId = () => props.pluginId || 'MediaOpenListBridge'
const storageRaw = (item) => item?.raw || item || {}
const sourceConfig = () => {
  if (props.initialConfig && Object.keys(props.initialConfig).length) return props.initialConfig
  if (props.config && Object.keys(props.config).length) return props.config
  return {}
}
const newId = () => {
  if (globalThis.crypto?.randomUUID) return globalThis.crypto.randomUUID()
  return `${Date.now()}-${Math.random()}`
}
const normalizeRule = (rule = {}, index = 0) => ({
  id: rule.id || newId(),
  enabled: rule.enabled ?? false,
  name: rule.name || `规则 ${index + 1}`,
  storage_id: rule.storage_id || '',
  media_dir: rule.media_dir || '',
  target_dir: rule.target_dir || '',
  api_interval: Number(rule.api_interval ?? 0),
  overwrite: rule.overwrite || 'skip',
  exclude_exts: rule.exclude_exts || '.tmp,.part',
  include_scraping: rule.include_scraping ?? true,
  smartstrm_tasks: Array.isArray(rule.smartstrm_tasks)
    ? rule.smartstrm_tasks.map((item) => String(item).trim()).filter(Boolean)
    : String(rule.smartstrm_tasks || '')
        .split(/[,，;；\r\n]+/)
        .map((item) => item.trim())
        .filter(Boolean),
  smartstrm_on_skipped: rule.smartstrm_on_skipped ?? false,
})
const normalize = () => {
  const source = sourceConfig()
  const rules = Array.isArray(source.rules) ? source.rules.map(normalizeRule) : []
  return {
    enabled: source.enabled ?? false,
    run_once: source.run_once ?? false,
    notify_summary: source.notify_summary ?? true,
    webhook_url: source.webhook_url || '',
    smartstrm_delay: Number(source.smartstrm_delay ?? 10),
    merge_delay: Number(source.merge_delay ?? 60),
    max_retries: Number(source.max_retries ?? 3),
    retry_interval: Number(source.retry_interval ?? 30),
    rules,
  }
}

const form = reactive(normalize())
if (Array.isArray(sourceConfig().storage_items) && sourceConfig().storage_items.length) {
  storageItems.value = sourceConfig().storage_items
}

const apiPath = (path) => `plugin/${effectivePluginId()}${path}`
const callApi = async (method, path, data, options) => {
  if (!props.api || typeof props.api[method] !== 'function') return null
  if (method === 'get') return props.api.get(path, options || { feedback: 'silent' })
  return props.api.post(path, data ?? {}, options || { feedback: 'silent' })
}
const loadStorages = async () => {
  loadingStorages.value = true
  try {
    const response = await callApi('get', apiPath('/storages'))
    if (response?.success) {
      const items = response.data?.items || []
      storageItems.value = items.length ? items : fallbackStorage
      for (const rule of form.rules) {
        if (!rule.storage_id && items.length) {
          rule.storage_id = items.find((item) => item.configured)?.id || items[0].id
        }
      }
    }
  } catch (error) {
    localError.value = '加载 OpenList 存储实例失败'
  } finally {
    loadingStorages.value = false
  }
}

const verifyRemote = async () => {
  if (verifyingRemote.value) return
  const confirmed = hostConfirm
    ? await hostConfirm({
        type: 'warn',
        title: '全量校验远端',
        content:
          '将忽略本地上传记录，按已保存的启用规则重新核对所有远端文件；缺失文件会按规则补传，可能耗时较长。',
        confirmText: '开始校验',
        cancelText: '取消',
      })
    : globalThis.confirm?.('忽略本地上传记录，重新核对所有启用规则的远端文件？')
  if (!confirmed) return
  verifyingRemote.value = true
  localError.value = ''
  try {
    const response = await callApi('post', apiPath('/verify-remote'), {})
    if (!response?.success) {
      localError.value = response?.message || '启动全量校验失败'
      hostToast?.error(localError.value)
      return
    }
    hostToast?.success(response.message || '已开始全量校验远端')
  } catch (error) {
    localError.value = '启动全量校验失败，请稍后重试'
  } finally {
    verifyingRemote.value = false
  }
}

const addRule = () => {
  const index = form.rules.length
  const firstConfigured = storageItems.value.find((item) => item.configured)
  const rule = normalizeRule(
    {
      id: newId(),
      enabled: true,
      name: `规则 ${index + 1}`,
      storage_id: firstConfigured?.id || storageItems.value[0]?.id || '',
      exclude_exts: '.tmp,.part',
      include_scraping: true,
    },
    index,
  )
  form.rules.push(rule)
  expandedRules.value = [rule.id]
}
const cloneRule = (rule) => {
  const cloned = { ...rule, id: newId(), name: `${rule.name || '规则'} 副本`, smartstrm_tasks: [...rule.smartstrm_tasks] }
  form.rules.push(cloned)
  expandedRules.value = [cloned.id]
}
const removeRule = async (index) => {
  const rule = form.rules[index]
  const confirmed = hostConfirm
    ? await hostConfirm({
        type: 'warn',
        title: '删除上传规则',
        content: `确认删除“${rule?.name || '未命名规则'}”吗？`,
        confirmText: '删除',
        cancelText: '取消',
      })
    : globalThis.confirm?.(`确认删除“${rule?.name || '未命名规则'}”吗？`)
  if (!confirmed) return
  form.rules.splice(index, 1)
}

const isAbsoluteLocalPath = (value) =>
  /^\//.test(value) || /^[A-Za-z]:[\\/]/.test(value)
const validWebhook = (value) => {
  try {
    const parsed = new URL(value)
    return parsed.protocol === 'http:' || parsed.protocol === 'https:'
  } catch {
    return false
  }
}
const validate = () => {
  if (
    Number(form.merge_delay) < 0 ||
    Number(form.smartstrm_delay) < 0 ||
    Number(form.max_retries) < 0 ||
    Number(form.retry_interval) < 0
  ) {
    return '等待和重试参数不能为负数'
  }
  if (form.webhook_url && !validWebhook(form.webhook_url.trim())) {
    return 'SmartStrm Webhook 地址必须是有效的 http(s) URL'
  }
  let hasSmartstrmTask = false
  for (let index = 0; index < form.rules.length; index += 1) {
    const rule = form.rules[index]
    const label = rule.name || `规则 ${index + 1}`
    if (!rule.enabled) continue
    if (!rule.storage_id) return `“${label}”未选择 OpenList 存储实例`
    if (!rule.media_dir || !isAbsoluteLocalPath(rule.media_dir.trim())) {
      return `“${label}”的媒体库目录必须是绝对路径`
    }
    if (!rule.target_dir.trim()) return `“${label}”未填写 OpenList 目标目录`
    const tasks = (rule.smartstrm_tasks || []).map((item) => String(item).trim()).filter(Boolean)
    if (tasks.length) {
      hasSmartstrmTask = true
      if (tasks.some((name) => name.length > 200)) return `“${label}”包含过长的 SmartStrm 任务名`
    }
  }
  if (hasSmartstrmTask && !form.webhook_url.trim()) {
    return '规则配置了 SmartStrm 任务，但未填写 Webhook 地址'
  }
  return ''
}
const saveConfig = () => {
  localError.value = validate()
  if (localError.value) {
    hostToast?.error(localError.value)
    return
  }
  emit('save', {
    enabled: !!form.enabled,
    run_once: !!form.run_once,
    notify_summary: !!form.notify_summary,
    webhook_url: form.webhook_url.trim(),
    smartstrm_delay: Math.max(0, Number(form.smartstrm_delay) || 0),
    merge_delay: Math.max(0, Number(form.merge_delay) || 0),
    max_retries: Math.max(0, Number(form.max_retries) || 0),
    retry_interval: Math.max(0, Number(form.retry_interval) || 0),
    rules: form.rules.map((rule, index) => ({
      id: rule.id || newId(),
      enabled: !!rule.enabled,
      name: rule.name || `规则 ${index + 1}`,
      storage_id: rule.storage_id,
      media_dir: rule.media_dir.trim(),
      target_dir: rule.target_dir.trim(),
      api_interval: Math.max(0, Number(rule.api_interval) || 0),
      overwrite: rule.overwrite || 'skip',
      exclude_exts: rule.exclude_exts || '',
      include_scraping: !!rule.include_scraping,
      smartstrm_tasks: (rule.smartstrm_tasks || []).map((item) => String(item).trim()).filter(Boolean),
      smartstrm_on_skipped: !!rule.smartstrm_on_skipped,
    })),
  })
}

onMounted(loadStorages)
</script>

<template>
  <v-sheet class="plugin-root mob-config pa-4 pa-sm-6 mx-auto" color="surface" max-width="1180" min-height="100%">
    <div class="d-flex align-start justify-space-between mb-6 ga-4">
      <div>
        <div class="text-h6 font-weight-medium">整理后上传 OpenList 并联动 SmartStrm</div>
        <div class="text-body-2 text-medium-emphasis">
          OpenList 上传完成后，按任务名触发 SmartStrm 的完整任务
        </div>
      </div>
      <v-btn variant="text" @click="emit('close')">关闭</v-btn>
    </div>

    <v-alert class="mb-5" density="comfortable" type="info" variant="tonal">
      SmartStrm 请求只包含 <code>event: a_task</code> 和 <code>task.name</code>。每个插件实例只连接一个 Webhook；
      多个 SmartStrm 请创建多个插件实例。HTTP 成功仅代表通知被接受，任务执行结果请在 SmartStrm 中查看。
    </v-alert>

    <v-card class="mb-5" variant="outlined">
      <v-card-title class="text-subtitle-1">基础设置</v-card-title>
      <v-card-text>
        <v-row dense>
          <v-col cols="12" sm="6">
            <v-switch v-model="form.enabled" color="primary" density="comfortable" hide-details label="启用插件" />
          </v-col>
          <v-col cols="12" sm="6">
            <div class="d-flex flex-wrap align-center ga-2">
              <v-switch
                v-model="form.run_once"
                class="flex-grow-0"
                color="warning"
                density="comfortable"
                hide-details
                label="立即运行一次"
              />
              <v-btn
                :loading="verifyingRemote"
                color="primary"
                prepend-icon="mdi-magnify"
                size="small"
                variant="tonal"
                @click="verifyRemote"
              >
                全量校验远端
              </v-btn>
            </div>
            <div class="text-caption text-medium-emphasis mt-1">
              立即运行只处理本地记录未命中的新增或变化文件，运行后开关会自动复位；全量校验忽略本地记录，
              按已保存的启用规则核对远端并补传缺失文件，可能耗时较长。
            </div>
          </v-col>
          <v-col cols="12">
            <v-switch
              v-model="form.notify_summary"
              color="primary"
              density="comfortable"
              hide-details
              label="上传任务完成后发送汇总通知"
            />
            <div class="text-caption text-medium-emphasis mt-1">
              通过 MoviePilot 已配置的通知渠道发送规则、结果、文件数量、错误和已排队的 SmartStrm 任务。
            </div>
          </v-col>
          <v-col cols="12">
            <v-text-field
              v-model="form.webhook_url"
              :append-inner-icon="showWebhook ? 'mdi-eye-off' : 'mdi-eye'"
              :type="showWebhook ? 'text' : 'password'"
              autocomplete="new-password"
              density="comfortable"
              hint="地址路径包含访问令牌，请从 SmartStrm 系统设置 → Webhook 获取，勿分享给他人"
              label="SmartStrm Webhook 地址"
              persistent-hint
              variant="outlined"
              @click:append-inner="showWebhook = !showWebhook"
            />
          </v-col>
          <v-col cols="12" sm="4">
            <v-text-field
              v-model.number="form.smartstrm_delay"
              density="comfortable"
              hint="上传完成后在本地等待多久再通知 SmartStrm，0 表示立即"
              label="SmartStrm 触发延时"
              min="0"
              persistent-hint
              suffix="秒"
              type="number"
              variant="outlined"
            />
          </v-col>
          <v-col cols="12" sm="4">
            <v-text-field v-model.number="form.merge_delay" density="comfortable" label="合并等待" min="0" suffix="秒" type="number" variant="outlined" />
          </v-col>
          <v-col cols="12" sm="4">
            <v-text-field v-model.number="form.max_retries" density="comfortable" label="上传失败重试" min="0" suffix="次" type="number" variant="outlined" />
          </v-col>
          <v-col cols="12" sm="4">
            <v-text-field v-model.number="form.retry_interval" density="comfortable" label="上传重试间隔" min="0" suffix="秒" type="number" variant="outlined" />
          </v-col>
        </v-row>
      </v-card-text>
    </v-card>

    <div class="d-flex justify-space-between align-center flex-wrap ga-3 mb-3">
      <div>
        <div class="text-subtitle-1 font-weight-medium">上传规则</div>
        <div class="text-caption text-medium-emphasis">
          {{ form.rules.filter((rule) => rule.enabled).length }}/{{ form.rules.length }} 条启用
        </div>
      </div>
      <v-btn color="primary" prepend-icon="mdi-plus" variant="tonal" @click="addRule">新增规则</v-btn>
    </div>

    <v-alert v-if="localError" class="mb-4" density="comfortable" type="error" variant="tonal">
      {{ localError }}
    </v-alert>
    <v-alert v-if="!form.rules.length" density="comfortable" type="warning" variant="tonal">
      当前没有上传规则，插件启用后不会上传，也不会通知 SmartStrm。
    </v-alert>

    <v-expansion-panels v-else v-model="expandedRules" multiple variant="accordion">
      <v-expansion-panel
        v-for="(rule, index) in form.rules"
        :key="rule.id || index"
        :value="rule.id || index"
        class="mb-3 border rounded"
        elevation="0"
      >
        <v-expansion-panel-title>
          <div class="d-flex align-center flex-wrap ga-2">
            <v-icon :color="rule.enabled ? 'primary' : 'disabled'" size="small">
              {{ rule.enabled ? 'mdi-check-circle' : 'mdi-pause-circle-outline' }}
            </v-icon>
            <span class="font-weight-medium">{{ rule.name || `规则 ${index + 1}` }}</span>
            <span class="text-caption text-medium-emphasis">{{ rule.media_dir || '未设置媒体库目录' }}</span>
            <v-chip v-if="rule.smartstrm_tasks?.length" size="x-small" variant="tonal">
              SmartStrm × {{ rule.smartstrm_tasks.length }}
            </v-chip>
          </div>
        </v-expansion-panel-title>
        <v-expansion-panel-text>
          <v-row dense>
            <v-col cols="12" sm="8">
              <v-text-field v-model="rule.name" density="comfortable" label="规则名称" variant="outlined" />
            </v-col>
            <v-col cols="12" sm="4" class="d-flex align-center">
              <v-switch v-model="rule.enabled" color="primary" density="comfortable" hide-details label="启用规则" />
            </v-col>
            <v-col cols="12" sm="5">
              <v-select
                v-model="rule.storage_id"
                :items="storageItems"
                :loading="loadingStorages"
                density="comfortable"
                hint="按已保存的存储实例 ID 上传，不自动切换其他账号"
                item-title="name"
                item-value="id"
                label="OpenList 存储实例"
                persistent-hint
                variant="outlined"
              >
                <template #item="{ props: itemProps, item }">
                  <v-list-item v-bind="itemProps" :subtitle="storageRaw(item).type">
                    <template #append>
                      <v-chip v-if="storageRaw(item).configured" color="success" size="x-small" variant="tonal">已配置</v-chip>
                      <v-chip v-else color="warning" size="x-small" variant="tonal">缺少地址或登录凭据</v-chip>
                    </template>
                  </v-list-item>
                </template>
              </v-select>
            </v-col>
            <v-col cols="12" sm="7">
              <v-text-field
                v-model="rule.target_dir"
                density="comfortable"
                hint="相对于所选 OpenList 存储的远端根目录"
                label="OpenList 目标目录"
                persistent-hint
                placeholder="/MoviePilot/Movies"
                variant="outlined"
              />
            </v-col>
            <v-col cols="12">
              <v-text-field
                v-model="rule.media_dir"
                density="comfortable"
                hint="MoviePilot 宿主机能够读取的本地媒体库绝对路径"
                label="本地媒体库目录"
                persistent-hint
                placeholder="/media/movies"
                variant="outlined"
              />
            </v-col>
            <v-col cols="12" sm="4">
              <v-select v-model="rule.overwrite" :items="overwriteOptions" density="comfortable" label="已存在时" item-title="title" item-value="value" variant="outlined" />
            </v-col>
            <v-col cols="12" sm="4">
              <v-text-field v-model.number="rule.api_interval" density="comfortable" label="上传请求间隔" min="0" suffix="秒" type="number" variant="outlined" />
            </v-col>
            <v-col cols="12" sm="4">
              <v-text-field v-model="rule.exclude_exts" density="comfortable" hint="逗号分隔" label="排除后缀" persistent-hint variant="outlined" />
            </v-col>
            <v-col cols="12" sm="6">
              <v-switch v-model="rule.include_scraping" color="primary" density="comfortable" hide-details label="同步刮削文件" />
            </v-col>
          </v-row>

          <v-divider class="my-5" />
          <div class="text-subtitle-2 mb-2">上传完成后的 SmartStrm 联动</div>
          <div class="text-body-2 text-medium-emphasis mb-4">
            填写 SmartStrm 中已存在的任务名。每个任务名分别发送最小请求并触发整个任务，不限定子目录，也不覆盖任务配置。
          </div>
          <v-row dense>
            <v-col cols="12">
              <v-combobox
                v-model="rule.smartstrm_tasks"
                chips
                closable-chips
                density="comfortable"
                hint="输入任务名后按回车；任务名须与 SmartStrm 中完全一致"
                label="SmartStrm 任务名"
                multiple
                persistent-hint
                variant="outlined"
              />
            </v-col>
            <v-col cols="12">
              <v-switch
                v-model="rule.smartstrm_on_skipped"
                color="primary"
                density="comfortable"
                hide-details
                label="远端文件已存在、没有实际新上传时也触发（默认关闭）"
              />
            </v-col>
          </v-row>

          <div class="d-flex flex-wrap ga-2 mt-4">
            <v-btn size="small" variant="text" prepend-icon="mdi-content-copy" @click="cloneRule(rule)">复制规则</v-btn>
            <v-btn color="error" size="small" variant="text" prepend-icon="mdi-delete-outline" @click="removeRule(index)">删除规则</v-btn>
          </div>
        </v-expansion-panel-text>
      </v-expansion-panel>
    </v-expansion-panels>

    <div class="d-flex justify-end flex-wrap ga-2 mt-6">
      <v-btn variant="text" @click="emit('close')">取消</v-btn>
      <v-btn color="primary" prepend-icon="mdi-content-save-outline" @click="saveConfig">保存配置</v-btn>
    </div>
  </v-sheet>
</template>

<style scoped>
.mob-config {
  min-width: 0;
}
.mob-config code {
  white-space: normal;
}
</style>
