# MediaOpenListBridge

这是面向 **MoviePilot V3** 的第三方插件仓库，当前只维护一个插件：

**整理后上传 OpenList 并联动 SmartStrm（`MediaOpenListBridge`）**

- 插件源码：[plugins.v3/mediaopenlistbridge/__init__.py](./plugins.v3/mediaopenlistbridge/__init__.py)
- 插件使用说明：[plugins.v3/mediaopenlistbridge/README.md](./plugins.v3/mediaopenlistbridge/README.md)
- V3 市场索引：[package.v3.json](./package.v3.json)
- 开发指南：[Plugin_Development.md](./Plugin_Development.md)

## 工作流程

1. MoviePilot 完成媒体整理，发送 `TransferComplete` 事件。
2. 插件按上传规则匹配本地媒体库目录，等待合并窗口后生成上传任务。
3. 通过规则选择的 OpenList 存储实例，将媒体、字幕和可选刮削文件上传到目标目录。
4. 上传任务终态保存后，根据联动条件为已配置的 SmartStrm 任务名创建持久通知记录。
5. 每个任务名分别请求 SmartStrm Webhook，只发送 `event` 与 `task.name`，触发整个任务。
6. 插件结果页分别展示上传结果与通知状态；失败通知可人工重新通知。

## 配置概要

在插件配置中进行以下设置：

- 启用插件，填写一个 SmartStrm Webhook 地址。
- 选择合并等待、上传重试次数和重试间隔。
- 添加一条或多条上传规则：选择 OpenList 兼容存储实例、本地媒体库绝对路径、OpenList 目标目录、覆盖策略等。
- 每条规则可填写多个 SmartStrm 任务名，并决定“全部文件已存在（`skipped`）”时是否也自动通知。

详细触发条件、通知重试策略和安全边界见[插件说明](./plugins.v3/mediaopenlistbridge/README.md)。

## V3 说明

- 本仓库不包含 V1/V2 插件，也不读取或迁移旧插件的配置、任务或历史数据。
- 新插件使用 `app.sdk` 稳定接口、V3 插件基类的实例数据保存能力和 Vue 联邦远程组件。
- 需要 MoviePilot `>=3.0.0`，并已在 SmartStrm 中创建好要触发的任务。
- 每个插件实例只绑定一个 SmartStrm Webhook；多个 SmartStrm 请创建多个插件实例。

## 开发与验证

```powershell
python -m compileall plugins.v3\mediaopenlistbridge
python -m unittest discover -s tests -t .
```

修改 Vue 页面后在[插件目录](./plugins.v3/mediaopenlistbridge/)执行：

```powershell
cmd /c npm run build
```

本仓库不包含 MoviePilot 主程序和前端。语法、纯逻辑、HTTP 协议和隔离宿主流程测试可以在本仓库运行；真实 V3 宿主加载、OpenList 上传和 SmartStrm 任务执行仍须在联调环境验证。
