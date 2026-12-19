<script setup>
import { computed, inject, onBeforeUnmount, onMounted, ref } from 'vue'

const props = defineProps({
  api: { type: Object, default: () => ({}) },
  pluginId: { type: String, default: '' },
  sourcePluginId: { type: String, default: '' },
  page: { type: [Object, Array], default: () => ({}) },
  config: { type: [Object, Array], default: () => [] },
})

const emit = defineEmits(['action', 'close', 'switch'])
const hostConfirm = inject('moviepilot:confirm', null)
const hostToast = inject('moviepilot:toast', null)

const TASK_PAGE_SIZE = 10
const DELIVERY_PAGE_SIZE = 20
const POLL_INTERVAL_MS = 3000
const effectivePluginId = () => props.pluginId || 'MediaOpenListBridge'
const apiPath = (path) => `plugin/${effectivePluginId()}${path}`

const tab = ref('tasks')
const loading = ref(false)
const actionLoading = ref('')
const errorMessage = ref('')
const tasks = ref([])
const taskPage = ref(1)
const taskTotal = ref(0)
const taskFailed = ref(0)
const taskActive = ref(0)
const deliveries = ref([])
const deliveryPage = ref(1)
const deliveryTotal = ref(0)
const deliveryFailed = ref(0)
const deliveryPending = ref(0)
const deliveryUnknown = ref(0)
const selectedTask = ref(null)
const detailOpen = ref(false)
let pollHandle = null

const taskPageCount = computed(() => Math.max(1, Math.ceil(taskTotal.value / TASK_PAGE_SIZE)))
const deliveryPageCount = computed(() => Math.max(1, Math.ceil(deliveryTotal.value / DELIVERY_PAGE_SIZE)))
const taskStatuses = {
  pending: { text: '等待中', color: 'grey' },
  running: { text: '上传中', color: 'primary' },
  success: { text: '成功', color: 'success' },
  failed: { text: '失败', color: 'error' },
  skipped: { text: '已跳过', color: 'warning' },
  cancelled: { text: '已取消', color: 'grey' },
}
const deliveryStatuses = {
  pending: { text: '等待发送', color: 'grey' },
  sending: { text: '发送中', color: 'primary' },
  retry_wait: { text: '等待重试', color: 'warning' },
  notified: { text: '通知已接受', color: 'success' },
  failed: { text: '通知失败', color: 'error' },
  unknown: { text: '结果未知', color: 'warning' },
  cancelled: { text: '已取消', color: 'grey' },
}
const taskStatus = (value) => taskStatuses[value] || { text: value || '未知', color: 'grey' }
const deliveryStatus = (value) => deliveryStatuses[value] || { text: value || '未知', color: 'grey' }
const formatTime = (value) => {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return String(value).replace('T', ' ')
  return date.toLocaleString('zh-CN', { hour12: false })
}
const errorSummary = (value, limit = 110) => {
  const text = String(value || '')
  return text.length > limit ? `${text.slice(0, limit)}…` : text || '-'
}
const callApi = async (method, path, data) => {
  if (!props.api || typeof props.api[method] !== 'function') return null
  const options = { feedback: 'silent' }
  if (method === 'get') return props.api.get(path, options)
  return props.api.post(path, data ?? {}, options)
}

const loadTasks = async () => {
  const response = await callApi('get', apiPath(`/tasks?page=${taskPage.value}&page_size=${TASK_PAGE_SIZE}`))
  if (!response?.success) {
    errorMessage.value = response?.message || '加载上传任务失败'
    return
  }
  const data = response.data || {}
  tasks.value = data.items || []
  taskTotal.value = Number(data.total) || 0
  taskFailed.value = Number(data.failed_total) || 0
  taskActive.value = Number(data.active_total) || 0
  taskPage.value = Number(data.page) || taskPage.value
  if (taskTotal.value && taskPage.value > taskPageCount.value) {
    taskPage.value = taskPageCount.value
  }
}
const loadDeliveries = async () => {
  const response = await callApi('get', apiPath(`/deliveries?page=${deliveryPage.value}&page_size=${DELIVERY_PAGE_SIZE}`))
  if (!response?.success) {
    errorMessage.value = response?.message || '加载 SmartStrm 通知失败'
    return
  }
  const data = response.data || {}
  deliveries.value = data.items || []
  deliveryTotal.value = Number(data.total) || 0
  deliveryFailed.value = Number(data.failed_total) || 0
  deliveryPending.value = Number(data.pending_total) || 0
  deliveryUnknown.value = Number(data.unknown_total) || 0
  deliveryPage.value = Number(data.page) || deliveryPage.value
  if (deliveryTotal.value && deliveryPage.value > deliveryPageCount.value) {
    deliveryPage.value = deliveryPageCount.value
  }
}
const refreshSelectedTask = async () => {
  const taskId = selectedTask.value?.id
  if (!detailOpen.value || !taskId) return
  const response = await callApi('get', apiPath(`/tasks/${taskId}`))
  if (response?.success && response.data?.task && detailOpen.value && selectedTask.value?.id === taskId) {
    selectedTask.value = response.data.task
  }
}
const loadAll = async (showSpinner = true) => {
  if (loading.value) return
  if (showSpinner) loading.value = true
  errorMessage.value = ''
  try {
    await Promise.all([loadTasks(), loadDeliveries(), refreshSelectedTask()])
    emit('action')
  } catch (error) {
    errorMessage.value = '刷新数据失败，请稍后重试'
  } finally {
    if (showSpinner) loading.value = false
  }
}
const changeTaskPage = async (page) => {
  if (page < 1 || page > taskPageCount.value) return
  taskPage.value = page
  await loadAll(false)
}
const changeDeliveryPage = async (page) => {
  if (page < 1 || page > deliveryPageCount.value) return
  deliveryPage.value = page
  await loadAll(false)
}
const showTaskDetail = async (task) => {
  selectedTask.value = task
  detailOpen.value = true
  if (!task?.id) return
  try {
    const response = await callApi('get', apiPath(`/tasks/${task.id}`))
    if (response?.success && response.data?.task && selectedTask.value?.id === task.id) {
      selectedTask.value = response.data.task
    }
  } catch {
    // 保留列表中的详情快照。
  }
}
const postAction = async (key, path, successMessage) => {
  actionLoading.value = key
  errorMessage.value = ''
  try {
    const response = await callApi('post', apiPath(path))
    if (!response?.success) {
      errorMessage.value = response?.message || '操作失败'
      hostToast?.error(errorMessage.value)
      return false
    }
    hostToast?.success(response.message || successMessage)
    await loadAll(false)
    return true
  } catch (error) {
    errorMessage.value = '操作失败，请稍后重试'
    return false
  } finally {
    actionLoading.value = ''
  }
}
const retryTask = async (task) => {
  if (!task || actionLoading.value) return
  await postAction(`task:${task.id}`, `/tasks/${task.id}/retry`, '已创建重试任务')
}
const rescanTask = async (task) => {
  if (!task || actionLoading.value) return
  await postAction(`task:${task.id}`, `/tasks/${task.id}/rescan`, '已创建扫描任务')
}
const retryDelivery = async (delivery) => {
  if (!delivery || actionLoading.value) return
  const confirmed = hostConfirm
    ? await hostConfirm({
        type: 'warn',
        title: '重新通知 SmartStrm',
        content: `将再次按任务名触发“${delivery.task_name}”。重复发送可能导致任务再次执行，确认继续吗？`,
        confirmText: '重新通知',
        cancelText: '取消',
      })
    : globalThis.confirm?.(`将再次触发“${delivery.task_name}”，确认继续吗？`)
  if (!confirmed) return
  await postAction(`delivery:${delivery.id}`, `/deliveries/${delivery.id}/retry`, '已重新排队通知')
}
const clearHistory = async () => {
  if (actionLoading.value) return
  const confirmed = hostConfirm
    ? await hostConfirm({
        type: 'warn',
        title: '清空终态历史',
        content: '将清空已完成的上传任务和已结束的通知记录，进行中的任务与待发送通知会保留。',
        confirmText: '清空',
        cancelText: '取消',
      })
    : globalThis.confirm?.('清空已完成的历史记录？进行中的任务会保留。')
  if (!confirmed) return
  actionLoading.value = 'clear'
  errorMessage.value = ''
  try {
    const response = await callApi('post', apiPath('/history/clear'))
    if (!response?.success) {
      errorMessage.value = response?.message || '清空历史失败'
      return
    }
    taskPage.value = 1
    deliveryPage.value = 1
    hostToast?.success('终态历史已清空')
    await loadAll(false)
  } catch {
    errorMessage.value = '清空历史失败，请稍后重试'
  } finally {
    actionLoading.value = ''
  }
}

onMounted(async () => {
  await loadAll()
  pollHandle = globalThis.setInterval(() => loadAll(false), POLL_INTERVAL_MS)
})
onBeforeUnmount(() => {
  if (pollHandle) globalThis.clearInterval(pollHandle)
})
</script>

<template>
  <v-sheet class="plugin-root mob-page pa-4 pa-sm-6 mx-auto" color="surface" max-width="1240" min-height="100%">
    <div class="d-flex justify-space-between align-start flex-wrap ga-3 mb-5">
      <div>
        <div class="text-h6 font-weight-medium">整理后上传 OpenList 并联动 SmartStrm</div>
        <div class="text-body-2 text-medium-emphasis">上传状态和通知结果分开记录，任务和当前详情每 3 秒自动刷新</div>
      </div>
      <div class="d-flex flex-wrap ga-2">
        <v-btn :loading="loading" prepend-icon="mdi-refresh" variant="tonal" @click="loadAll(true)">刷新</v-btn>
        <v-btn
          color="error"
          :disabled="!!actionLoading"
          :loading="actionLoading === 'clear'"
          prepend-icon="mdi-delete-sweep-outline"
          title="清空已结束的上传任务与通知历史"
          variant="tonal"
          @click="clearHistory"
        >清空</v-btn>
        <v-btn color="primary" prepend-icon="mdi-cog-outline" variant="tonal" @click="emit('switch')">配置</v-btn>
      </div>
    </div>

    <v-alert v-if="errorMessage" class="mb-4" density="comfortable" type="error" variant="tonal" closable @click:close="errorMessage = ''">
      {{ errorMessage }}
    </v-alert>

    <v-row dense class="mb-4">
      <v-col cols="6" sm="3">
        <v-card variant="tonal"><v-card-text><div class="text-caption">上传任务</div><div class="text-h5">{{ taskTotal }}</div></v-card-text></v-card>
      </v-col>
      <v-col cols="6" sm="3">
        <v-card variant="tonal"><v-card-text><div class="text-caption">上传失败 / 执行中</div><div class="text-h5">{{ taskFailed }} / {{ taskActive }}</div></v-card-text></v-card>
      </v-col>
      <v-col cols="6" sm="3">
        <v-card variant="tonal"><v-card-text><div class="text-caption">通知待处理</div><div class="text-h5">{{ deliveryPending }}</div></v-card-text></v-card>
      </v-col>
      <v-col cols="6" sm="3">
        <v-card variant="tonal"><v-card-text><div class="text-caption">通知失败 / 未知</div><div class="text-h5">{{ deliveryFailed }} / {{ deliveryUnknown }}</div></v-card-text></v-card>
      </v-col>
    </v-row>

    <v-tabs v-model="tab" color="primary" class="mb-4">
      <v-tab value="tasks">上传任务</v-tab>
      <v-tab value="deliveries">SmartStrm 通知</v-tab>
    </v-tabs>

    <div v-if="tab === 'tasks'">
      <v-alert v-if="!tasks.length" density="comfortable" type="info" variant="tonal">暂无上传任务</v-alert>
      <div v-else class="mob-table-wrap">
        <v-table density="comfortable" fixed-header hover>
          <thead>
            <tr>
              <th>名称 / 规则</th>
              <th>状态</th>
              <th>文件</th>
              <th>时间</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="task in tasks" :key="task.id">
              <td class="mob-name-cell">
                <div class="font-weight-medium">{{ task.display_name || task.id }}</div>
                <div class="text-caption text-medium-emphasis">{{ task.rule_name || '-' }}</div>
                <div class="text-caption text-error">{{ errorSummary(task.error, 90) }}</div>
              </td>
              <td><v-chip :color="taskStatus(task.status).color" size="small" variant="tonal">{{ taskStatus(task.status).text }}</v-chip></td>
              <td>
                <div>{{ task.file_count }} 个文件</div>
                <div class="text-caption text-medium-emphasis">成功 {{ task.success_count }} · 跳过 {{ task.skipped_count }} · 失败 {{ task.failed_count }}</div>
              </td>
              <td>
                <div class="text-caption">{{ formatTime(task.created_at) }}</div>
                <div class="text-caption text-medium-emphasis">结束 {{ formatTime(task.finished_at) }}</div>
              </td>
              <td>
                <div class="d-flex flex-wrap ga-1">
                  <v-btn size="small" variant="text" @click="showTaskDetail(task)">详情</v-btn>
                  <v-btn v-if="task.status === 'failed'" :loading="actionLoading === `task:${task.id}`" color="primary" size="small" variant="text" @click="retryTask(task)">重试上传</v-btn>
                  <v-btn v-if="!['pending', 'running'].includes(task.status)" :loading="actionLoading === `task:${task.id}`" size="small" variant="text" @click="rescanTask(task)">扫描同步</v-btn>
                </div>
              </td>
            </tr>
          </tbody>
        </v-table>
      </div>
      <div v-if="taskPageCount > 1" class="d-flex justify-end align-center ga-2 mt-4">
        <v-btn :disabled="taskPage <= 1" icon="mdi-chevron-left" size="small" variant="text" @click="changeTaskPage(taskPage - 1)" />
        <span class="text-caption">{{ taskPage }} / {{ taskPageCount }}</span>
        <v-btn :disabled="taskPage >= taskPageCount" icon="mdi-chevron-right" size="small" variant="text" @click="changeTaskPage(taskPage + 1)" />
      </div>
    </div>

    <div v-else>
      <v-alert v-if="!deliveries.length" density="comfortable" type="info" variant="tonal">暂无 SmartStrm 通知记录</v-alert>
      <div v-else class="mob-table-wrap">
        <v-table density="comfortable" fixed-header hover>
          <thead>
            <tr>
              <th>媒体 / 任务名</th>
              <th>通知状态</th>
              <th>尝试次数</th>
              <th>更新时间</th>
              <th>说明</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="delivery in deliveries" :key="delivery.id">
              <td class="mob-name-cell">
                <div class="font-weight-medium">{{ delivery.display_name || delivery.upload_task_id || '-' }}</div>
                <div class="text-caption text-medium-emphasis">SmartStrm 任务：{{ delivery.task_name }}</div>
              </td>
              <td>
                <v-chip :color="deliveryStatus(delivery.status).color" size="small" variant="tonal">{{ deliveryStatus(delivery.status).text }}</v-chip>
              </td>
              <td>
                <div>{{ delivery.attempts }} 次</div>
                <div v-if="delivery.manual_retries" class="text-caption text-medium-emphasis">人工重新通知 {{ delivery.manual_retries }} 次</div>
              </td>
              <td>
                <div class="text-caption">{{ formatTime(delivery.updated_at) }}</div>
                <div v-if="delivery.notified_at" class="text-caption text-success">接受于 {{ formatTime(delivery.notified_at) }}</div>
              </td>
              <td class="mob-name-cell">
                <div class="text-caption">{{ errorSummary(delivery.error, 100) }}</div>
                <div v-if="delivery.http_status" class="text-caption text-medium-emphasis">HTTP {{ delivery.http_status }}</div>
              </td>
              <td>
                <v-btn
                  v-if="['failed', 'unknown', 'cancelled'].includes(delivery.status)"
                  :loading="actionLoading === `delivery:${delivery.id}`"
                  color="primary"
                  size="small"
                  variant="text"
                  @click="retryDelivery(delivery)"
                >重新通知</v-btn>
              </td>
            </tr>
          </tbody>
        </v-table>
      </div>
      <div v-if="deliveryPageCount > 1" class="d-flex justify-end align-center ga-2 mt-4">
        <v-btn :disabled="deliveryPage <= 1" icon="mdi-chevron-left" size="small" variant="text" @click="changeDeliveryPage(deliveryPage - 1)" />
        <span class="text-caption">{{ deliveryPage }} / {{ deliveryPageCount }}</span>
        <v-btn :disabled="deliveryPage >= deliveryPageCount" icon="mdi-chevron-right" size="small" variant="text" @click="changeDeliveryPage(deliveryPage + 1)" />
      </div>
    </div>

    <v-dialog v-model="detailOpen" max-width="960">
      <v-card v-if="selectedTask">
        <v-card-title class="d-flex align-center justify-space-between ga-4">
          <span class="text-subtitle-1">{{ selectedTask.display_name || selectedTask.id }}</span>
          <v-btn icon="mdi-close" variant="text" @click="detailOpen = false" />
        </v-card-title>
        <v-card-text>
          <div class="d-flex flex-wrap ga-2 mb-4">
            <v-chip :color="taskStatus(selectedTask.status).color" size="small" variant="tonal">{{ taskStatus(selectedTask.status).text }}</v-chip>
            <v-chip size="small" variant="outlined">{{ selectedTask.rule_name }}</v-chip>
            <v-chip size="small" variant="outlined">{{ selectedTask.storage_id }}</v-chip>
          </div>
          <div class="text-body-2 mb-1"><strong>本地目录：</strong>{{ selectedTask.source_dir }}</div>
          <div class="text-body-2 mb-1"><strong>OpenList 目标：</strong>{{ selectedTask.target_dir }}</div>
          <div v-if="selectedTask.error" class="text-body-2 text-error mb-3"><strong>错误：</strong>{{ selectedTask.error }}</div>
          <div class="mob-table-wrap">
            <v-table density="compact">
              <thead><tr><th>本地文件</th><th>OpenList 路径</th><th>状态</th><th>说明</th></tr></thead>
              <tbody>
                <tr v-for="file in selectedTask.files" :key="file.local_path">
                  <td class="mob-path-cell">{{ file.local_path }}</td>
                  <td class="mob-path-cell">{{ file.remote_path }}</td>
                  <td><v-chip :color="taskStatus(file.status).color" size="x-small" variant="tonal">{{ taskStatus(file.status).text }}</v-chip></td>
                  <td class="mob-path-cell">{{ file.message || '-' }}</td>
                </tr>
              </tbody>
            </v-table>
          </div>
        </v-card-text>
        <v-card-actions class="justify-end">
          <v-btn variant="text" @click="detailOpen = false">关闭</v-btn>
        </v-card-actions>
      </v-card>
    </v-dialog>
  </v-sheet>
</template>

<style scoped>
.mob-page {
  min-width: 0;
}
.mob-table-wrap {
  overflow-x: auto;
}
.mob-name-cell {
  min-width: 180px;
}
.mob-path-cell {
  min-width: 220px;
  overflow-wrap: anywhere;
}
</style>
