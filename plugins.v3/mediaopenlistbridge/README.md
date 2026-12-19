# MediaOpenListBridge

在 MoviePilot 中整理媒体后上传 OpenList，并在上传完成后联动 SmartStrm。面向 MoviePilot V3。

## 功能

- 监听 MoviePilot `TransferComplete` 事件，按规则匹配整理后的本地媒体库路径。
- 上传媒体、字幕和可选刮削文件到指定 OpenList 存储实例与远端目录。
- 支持合并等待、覆盖/跳过/自动重命名、请求间隔、失败重试、任务详情、手动重试和扫描同步。跳过已存在文件时优先使用按任务缓存的远端目录列表，列表命中直接跳过且不等待上传间隔；未命中或列表失败仍回退到逐文件 `/api/fs/get` 探测。
- 配置页提供“立即运行一次”开关，保存后扫描每条启用规则的媒体目录并创建上传任务，用于排错或补传。
- 上传任务结束时通过 MoviePilot 已配置的通知渠道发送精简汇总通知：标题包含上传结果和任务名，正文突出关键数量，只保留目标目录、必要的规则与错误信息、SmartStrm 状态和本地可读时间；通知不带跳转插件详情页的链接，可在配置页关闭。
- 上传任务终态保存后，为规则配置的 SmartStrm 任务名逐个发送最小通知请求。
- SmartStrm 通知默认在上传完成后本地等待 10 秒再发送，可在配置页调整；等待时间不写入 Webhook 请求体。
- 上传结果与通知结果分别保存；通知失败不会修改上传状态，也不会触发重新上传。

## SmartStrm 契约

每个插件实例只配置一个 SmartStrm Webhook 地址。通知请求只包含：

```json
{
  "event": "a_task",
  "task": {
    "name": "movie_task"
  }
}
```

插件不发送 `storage_path`、`delay`、`debounce`、`strm`、`incremental` 等字段。任务是否存在、任务扫描范围、STRM 设置和执行结果均由 SmartStrm 管理。

“SmartStrm 触发延时”默认 10 秒，是插件在本地的排队等待，用来等待云端目录/缓存稳定；设为 0 立即发送。人工“重新通知”不等待该延时。

### 自动通知条件

- 上传任务无失败、无取消，且至少一个媒体文件本次上传成功，或
- 规则开启“远端文件已存在、没有实际新上传时也触发”，并且至少一个媒体文件已确认存在（`success` 或 `skipped`）。
- 只有字幕、封面或 NFO 成功时不触发。
- 存在失败文件时不自动触发；手动重试或扫描同步达到成功终态后由新任务触发。

### 通知状态

- HTTP 2xx：`notified`，表示通知已被 SmartStrm 接受，不代表 STRM 已生成或任务已经完成。
- 连接失败、408、425、429、5xx：最多尝试 3 次，前两次失败分别等待 30 秒、120 秒后重试。
- 普通 4xx、TLS 错误和不跟随的重定向：`failed`，不自动重试。
- 请求超时或发送过程中进程中断：`unknown`，不自动重试，可人工确认后重新通知。
- 插件重载时，未发送且 Webhook 地址未变化的通知继续排队；Webhook 地址变更后旧通知标记 `cancelled`，不会发往新地址。

SmartStrm 接口没有幂等键，插件不承诺“恰好执行一次”。网络超时或进程在请求已送出后中断时，服务端可能已经执行任务，需要到 SmartStrm 确认。

## 存储实例

每条上传规则保存一个 OpenList 兼容存储实例 ID。执行时通过 MoviePilot V3 稳定存储接口按 ID 读取当前配置；支持 V3 内置 OpenList/Alist 的三种登录方式：永久令牌、用户名密码（向 `/api/auth/login` 换取会话令牌）和访客模式。实例被删除时任务失败，不会回退到其他同类型账号。当前使用 OpenList 兼容的 `/api/fs/get`、`/api/fs/mkdir` 和 `/api/fs/put` 直连上传，不依赖 V2 的存储回退逻辑。

存储实例的读取结果会记录到插件日志：`storage_id`、`type`、`name`、`configured`、`auth_mode`、`config_keys` 和脱敏的 `note`。日志不会输出地址、令牌或密码。

## 数据与隔离

- 配置、上传任务、通知记录通过 `_PluginBase` 保存接口写入，作用域是当前运行实例。
- 同一份代码可由宿主创建多个插件实例；每个实例有自己的 Webhook 地址、规则、线程和运行数据。
- 运行状态不写入插件源码目录。
- Webhook 地址保存在插件配置中，但不会写入任务/通知记录、日志或 API 输出。

## 本地开发

在插件目录构建 Vue 联邦组件：

```powershell
cmd /c npm run build
```

从仓库根目录运行语法与测试：

```powershell
python -m compileall plugins.v3\mediaopenlistbridge
python -m unittest discover -s tests -t .
```

流程测试需要宿主提供的 Pydantic。没有真实 MoviePilot 宿主时，测试使用隔离的最小宿主桩；真实事件载荷、存储实例、Vue 页面加载和 SmartStrm 执行结果仍需在 MoviePilot V3 与 SmartStrm 联调确认。

## 发布注意

MoviePilot V3 会按 `plugin_version` 长期缓存联邦入口。任何重新构建的产物或替换过的
Release 压缩包都必须使用新的、从未发布过的版本号，不能复用旧版本号覆盖发布，否则
浏览器中的旧 `remoteEntry.js` 会继续引用已不存在的旧分块。
