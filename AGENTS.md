# AGENTS.md

本仓库是面向 **MoviePilot V3** 的第三方插件仓库，只维护一个 V3 插件
`MediaOpenListBridge`。不要重新引入 V1/V2 插件目录、索引或兼容代码。

## 开始前阅读

1. `README.md`
2. `Plugin_Development.md`（MoviePilot V3 插件开发指南）
3. `package.v3.json` 中 `MediaOpenListBridge` 条目
4. 目标插件目录与 `plugins.v3/mediaopenlistbridge/README.md`

本仓库不包含 MoviePilot 主程序或前端。插件运行依赖宿主提供的 `app.sdk`、
`app.schemas` 和插件基类；不要复制宿主实现。

## 目录

- `plugins.v3/mediaopenlistbridge/__init__.py`：V3 插件入口、API 和后台状态机
- `plugins.v3/mediaopenlistbridge/core.py`：纯规则、路径与上传完成判定
- `plugins.v3/mediaopenlistbridge/transfer.py`：V3 整理事件解析
- `plugins.v3/mediaopenlistbridge/openlist.py`：OpenList 兼容上传
- `plugins.v3/mediaopenlistbridge/smartstrm.py`：SmartStrm 最小请求与通知结果
- `plugins.v3/mediaopenlistbridge/transport.py`：标准库 HTTP 传输
- `plugins.v3/mediaopenlistbridge/src/`：Vue 配置页与结果页
- `plugins.v3/mediaopenlistbridge/dist/assets/`：构建后需保留的联邦产物
- `tests/v3/mediaopenlistbridge/`：不依赖真实账号的测试
- `package.v3.json`：V3 市场元数据

## 优先遵守的合同

- 插件 ID / 主类名是 `MediaOpenListBridge`，目录必须是 `mediaopenlistbridge`。
- 新代码只使用 V3 稳定入口，例如 `app.sdk.plugin`、`app.sdk.events`、
  `app.sdk.logging`、`app.sdk.services`；不要使用 `app.core.*`、`app.helper.*`、
  `app.utils.*`。
- 配置、运行数据使用插件基类作用域接口；不要使用模块级可变全局状态或写死源插件 ID。
  这是分身隔离的基础。
- 一个插件实例只有一个 SmartStrm Webhook 地址，每条上传规则可有多个任务名。
- SmartStrm 请求只允许 `{"event":"a_task","task":{"name":"..."}}`。除非需求明确改变，
  不发送 `storage_path`、`delay`、`debounce`、`strm`、`incremental` 等覆盖项。
- 只有上传终态满足条件才生成通知；部分失败、取消、仅字幕成功不得通知。全部 `skipped`
  默认不自动通知，除非规则开启 `smartstrm_on_skipped`。
- 上传与通知分别记录，通知失败不能改变上传状态或重建上传任务。
- HTTP 2xx 只代表 SmartStrm 接受了通知，不代表任务执行完成。接口没有幂等键，
  不要承诺“恰好执行一次”。
- 不读取或迁移旧 V2 插件数据。

## 修改原则

- 只修改 `MediaOpenListBridge`、其测试、必要文档和 `package.v3.json` 对应节点。
- 不重排无关 JSON，不顺手修改无关图标或资源。
- OpenList 存储必须按精确实例 ID 解析，删除账号时不得回落到其他同类型账号。
- Webhook 地址含访问令牌。不要写入任务/通知记录、日志、API 输出或提交到文档。
- 外部请求必须带超时、限制响应大小、处理空值与异常；长任务要响应停止信号。
- 后台线程必须由当前实例持有，停用、重载时释放；旧线程不得把状态写回新实例。
- 新增类和方法要有说明职责的文档字符串或注释。

## 前端边界

- 页面使用 Vue 联邦远程组件，并通过 props 的 `api`、`pluginId` 调用当前实例接口。
- 不要导入 `vuetify/styles` 或在远程 CSS 中定义全局 Vuetify/MDI 规则。
- 修改 `src/` 后在插件目录运行已确认的构建命令：

```powershell
cmd /c npm run build
```

构建产物在插件目录的 `dist/assets/`；构建脚本会清理预览入口并触碰 `__init__.py`
时间戳。不要手工把产物复制进 MoviePilot 主程序目录。

## 已确认命令

```powershell
python --version
python -m compileall plugins.v3\mediaopenlistbridge
python -m unittest discover -s tests -t .
cmd /c npm run build
git diff --check
```

`cmd /c npm run build` 的 workdir 是 `plugins.v3\mediaopenlistbridge`。
流程测试在真实 MoviePilot 宿主环境中可使用宿主 Pydantic；没有宿主时应跳过需要
Pydantic/宿主桩的用例。静态编译和纯逻辑测试不能替代真实 V3 加载、真实 OpenList
上传与真实 SmartStrm 任务验收。

## 安全边界

- 不读取 `.env*`。
- 不提交密钥、Token、Cookie、证书或完整认证头。
- 不编辑 `__pycache__` 等生成文件。
- 不执行破坏性 git 或文件操作，除非用户明确要求。
- 不在日志或 API 中输出 SmartStrm Webhook 地址、存储令牌或完整请求异常原文。

## 元数据与版本

修改功能或发布时同步更新：

- 插件类 `plugin_version`
- 插件类 `plugin_name` / `plugin_desc`
- `package.v3.json` 对应条目的 `version`、`name`、`description`
- `history` 当前版本置顶，按语义版本降序排列

`system_version` 表示实际依赖的最低 V3 宿主能力，不要为兼容旧版降低到未验证范围。

**已经发布的版本号不得复用。** V3 静态资源入口按 `plugin_version` 生成带 `v` 参数的
长期不可变缓存地址；只要重新构建了 Vue 产物、修改了页面标题，或替换了 Release
压缩包内容，就要提升到一个从未发布过的版本号，否则浏览器可能继续加载旧的
`remoteEntry.js` 并引用已被删除的分块。
