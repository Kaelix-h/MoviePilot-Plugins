import { a as __mf_11, b as __mf_8, d as __mf_17, f as __mf_18, g as __mf_4, h as __mf_3, i as __mf_10, l as __mf_15, m as __mf_2, o as __mf_12, p as __mf_19, r as __mf_1, s as __mf_13, t as _plugin_vue_export_helper_default, u as __mf_16, v as __mf_6, x as __mf_9, y as __mf_7 } from "./_plugin-vue_export-helper-YRvka41m.js";
// src/Config.vue
var _hoisted_1 = { class: "d-flex align-start justify-space-between mb-6 ga-4" };
var _hoisted_2 = { class: "d-flex flex-wrap align-center ga-2" };
var _hoisted_3 = { class: "d-flex justify-space-between align-center flex-wrap ga-3 mb-3" };
var _hoisted_4 = { class: "text-caption text-medium-emphasis" };
var _hoisted_5 = { class: "d-flex align-center flex-wrap ga-2" };
var _hoisted_6 = { class: "font-weight-medium" };
var _hoisted_7 = { class: "text-caption text-medium-emphasis" };
var _hoisted_8 = { class: "d-flex flex-wrap ga-2 mt-4" };
var _hoisted_9 = { class: "d-flex justify-end flex-wrap ga-2 mt-6" };
var Config_default = /*#__PURE__*/ _plugin_vue_export_helper_default({
	__name: "Config",
	props: {
		initialConfig: {
			type: Object,
			default: () => ({})
		},
		config: {
			type: Object,
			default: () => ({})
		},
		api: {
			type: Object,
			default: () => ({})
		},
		pluginId: {
			type: String,
			default: ""
		},
		sourcePluginId: {
			type: String,
			default: ""
		}
	},
	emits: [
		"save",
		"close",
		"switch",
		"action"
	],
	setup(__props, { emit: __emit }) {
		const props = __props;
		const emit = __emit;
		const hostToast = __mf_12("moviepilot:toast", null);
		const hostConfirm = __mf_12("moviepilot:confirm", null);
		const overwriteOptions = [
			{
				title: "跳过已存在文件",
				value: "skip"
			},
			{
				title: "覆盖已存在文件",
				value: "overwrite"
			},
			{
				title: "自动重命名",
				value: "rename"
			}
		];
		const fallbackStorage = [{
			id: "",
			name: "未发现 OpenList 兼容存储",
			type: "",
			configured: false
		}];
		const storageItems = __mf_2(fallbackStorage);
		const expandedRules = __mf_2([]);
		const loadingStorages = __mf_2(false);
		const showWebhook = __mf_2(false);
		const localError = __mf_2("");
		const verifyingRemote = __mf_2(false);
		const effectivePluginId = () => props.pluginId || "MediaOpenListBridge";
		const storageRaw = (item) => item?.raw || item || {};
		const sourceConfig = () => {
			if (props.initialConfig && Object.keys(props.initialConfig).length) return props.initialConfig;
			if (props.config && Object.keys(props.config).length) return props.config;
			return {};
		};
		const newId = () => {
			if (globalThis.crypto?.randomUUID) return globalThis.crypto.randomUUID();
			return `${Date.now()}-${Math.random()}`;
		};
		const normalizeRule = (rule = {}, index = 0) => ({
			id: rule.id || newId(),
			enabled: rule.enabled ?? false,
			name: rule.name || `规则 ${index + 1}`,
			storage_id: rule.storage_id || "",
			media_dir: rule.media_dir || "",
			target_dir: rule.target_dir || "",
			api_interval: Number(rule.api_interval ?? 0),
			overwrite: rule.overwrite || "skip",
			exclude_exts: rule.exclude_exts || ".tmp,.part",
			include_scraping: rule.include_scraping ?? true,
			smartstrm_tasks: Array.isArray(rule.smartstrm_tasks) ? rule.smartstrm_tasks.map((item) => String(item).trim()).filter(Boolean) : String(rule.smartstrm_tasks || "").split(/[,，;；\r\n]+/).map((item) => item.trim()).filter(Boolean),
			smartstrm_on_skipped: rule.smartstrm_on_skipped ?? false
		});
		const normalize = () => {
			const source = sourceConfig();
			const rules = Array.isArray(source.rules) ? source.rules.map(normalizeRule) : [];
			return {
				enabled: source.enabled ?? false,
				run_once: source.run_once ?? false,
				notify_summary: source.notify_summary ?? true,
				webhook_url: source.webhook_url || "",
				smartstrm_delay: Number(source.smartstrm_delay ?? 10),
				merge_delay: Number(source.merge_delay ?? 60),
				max_retries: Number(source.max_retries ?? 3),
				retry_interval: Number(source.retry_interval ?? 30),
				rules
			};
		};
		const form = __mf_1(normalize());
		if (Array.isArray(sourceConfig().storage_items) && sourceConfig().storage_items.length) storageItems.value = sourceConfig().storage_items;
		const apiPath = (path) => `plugin/${effectivePluginId()}${path}`;
		const callApi = async (method, path, data, options) => {
			if (!props.api || typeof props.api[method] !== "function") return null;
			if (method === "get") return props.api.get(path, options || { feedback: "silent" });
			return props.api.post(path, data ?? {}, options || { feedback: "silent" });
		};
		const loadStorages = async () => {
			loadingStorages.value = true;
			try {
				const response = await callApi("get", apiPath("/storages"));
				if (response?.success) {
					const items = response.data?.items || [];
					storageItems.value = items.length ? items : fallbackStorage;
					for (const rule of form.rules) if (!rule.storage_id && items.length) rule.storage_id = items.find((item) => item.configured)?.id || items[0].id;
				}
			} catch (error) {
				localError.value = "加载 OpenList 存储实例失败";
			} finally {
				loadingStorages.value = false;
			}
		};
		const verifyRemote = async () => {
			if (verifyingRemote.value) return;
			if (!(hostConfirm ? await hostConfirm({
				type: "warn",
				title: "全量校验远端",
				content: "将忽略本地上传记录，按已保存的启用规则重新核对所有远端文件；缺失文件会按规则补传，可能耗时较长。",
				confirmText: "开始校验",
				cancelText: "取消"
			}) : globalThis.confirm?.("忽略本地上传记录，重新核对所有启用规则的远端文件？"))) return;
			verifyingRemote.value = true;
			localError.value = "";
			try {
				const response = await callApi("post", apiPath("/verify-remote"), {});
				if (!response?.success) {
					localError.value = response?.message || "启动全量校验失败";
					hostToast?.error(localError.value);
					return;
				}
				hostToast?.success(response.message || "已开始全量校验远端");
			} catch (error) {
				localError.value = "启动全量校验失败，请稍后重试";
			} finally {
				verifyingRemote.value = false;
			}
		};
		const addRule = () => {
			const index = form.rules.length;
			const firstConfigured = storageItems.value.find((item) => item.configured);
			const rule = normalizeRule({
				id: newId(),
				enabled: true,
				name: `规则 ${index + 1}`,
				storage_id: firstConfigured?.id || storageItems.value[0]?.id || "",
				exclude_exts: ".tmp,.part",
				include_scraping: true
			}, index);
			form.rules.push(rule);
			expandedRules.value = [rule.id];
		};
		const cloneRule = (rule) => {
			const cloned = {
				...rule,
				id: newId(),
				name: `${rule.name || "规则"} 副本`,
				smartstrm_tasks: [...rule.smartstrm_tasks]
			};
			form.rules.push(cloned);
			expandedRules.value = [cloned.id];
		};
		const removeRule = async (index) => {
			const rule = form.rules[index];
			if (!(hostConfirm ? await hostConfirm({
				type: "warn",
				title: "删除上传规则",
				content: `确认删除“${rule?.name || "未命名规则"}”吗？`,
				confirmText: "删除",
				cancelText: "取消"
			}) : globalThis.confirm?.(`确认删除“${rule?.name || "未命名规则"}”吗？`))) return;
			form.rules.splice(index, 1);
		};
		const isAbsoluteLocalPath = (value) => /^\//.test(value) || /^[A-Za-z]:[\\/]/.test(value);
		const validWebhook = (value) => {
			try {
				const parsed = new URL(value);
				return parsed.protocol === "http:" || parsed.protocol === "https:";
			} catch {
				return false;
			}
		};
		const validate = () => {
			if (Number(form.merge_delay) < 0 || Number(form.smartstrm_delay) < 0 || Number(form.max_retries) < 0 || Number(form.retry_interval) < 0) return "等待和重试参数不能为负数";
			if (form.webhook_url && !validWebhook(form.webhook_url.trim())) return "SmartStrm Webhook 地址必须是有效的 http(s) URL";
			let hasSmartstrmTask = false;
			for (let index = 0; index < form.rules.length; index += 1) {
				const rule = form.rules[index];
				const label = rule.name || `规则 ${index + 1}`;
				if (!rule.enabled) continue;
				if (!rule.storage_id) return `“${label}”未选择 OpenList 存储实例`;
				if (!rule.media_dir || !isAbsoluteLocalPath(rule.media_dir.trim())) return `“${label}”的媒体库目录必须是绝对路径`;
				if (!rule.target_dir.trim()) return `“${label}”未填写 OpenList 目标目录`;
				const tasks = (rule.smartstrm_tasks || []).map((item) => String(item).trim()).filter(Boolean);
				if (tasks.length) {
					hasSmartstrmTask = true;
					if (tasks.some((name) => name.length > 200)) return `“${label}”包含过长的 SmartStrm 任务名`;
				}
			}
			if (hasSmartstrmTask && !form.webhook_url.trim()) return "规则配置了 SmartStrm 任务，但未填写 Webhook 地址";
			return "";
		};
		const saveConfig = () => {
			localError.value = validate();
			if (localError.value) {
				hostToast?.error(localError.value);
				return;
			}
			emit("save", {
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
					overwrite: rule.overwrite || "skip",
					exclude_exts: rule.exclude_exts || "",
					include_scraping: !!rule.include_scraping,
					smartstrm_tasks: (rule.smartstrm_tasks || []).map((item) => String(item).trim()).filter(Boolean),
					smartstrm_on_skipped: !!rule.smartstrm_on_skipped
				}))
			});
		};
		__mf_15(loadStorages);
		return (_ctx, _cache) => {
			const _component_v_btn = __mf_18("v-btn");
			const _component_v_alert = __mf_18("v-alert");
			const _component_v_card_title = __mf_18("v-card-title");
			const _component_v_switch = __mf_18("v-switch");
			const _component_v_col = __mf_18("v-col");
			const _component_v_text_field = __mf_18("v-text-field");
			const _component_v_row = __mf_18("v-row");
			const _component_v_card_text = __mf_18("v-card-text");
			const _component_v_card = __mf_18("v-card");
			const _component_v_icon = __mf_18("v-icon");
			const _component_v_chip = __mf_18("v-chip");
			const _component_v_expansion_panel_title = __mf_18("v-expansion-panel-title");
			const _component_v_list_item = __mf_18("v-list-item");
			const _component_v_select = __mf_18("v-select");
			const _component_v_divider = __mf_18("v-divider");
			const _component_v_combobox = __mf_18("v-combobox");
			const _component_v_expansion_panel_text = __mf_18("v-expansion-panel-text");
			const _component_v_expansion_panel = __mf_18("v-expansion-panel");
			const _component_v_expansion_panels = __mf_18("v-expansion-panels");
			const _component_v_sheet = __mf_18("v-sheet");
			return __mf_16(), __mf_6(_component_v_sheet, {
				class: "plugin-root mob-config pa-4 pa-sm-6 mx-auto",
				color: "surface",
				"max-width": "1180",
				"min-height": "100%"
			}, {
				default: __mf_19(() => [
					__mf_9("div", _hoisted_1, [_cache[13] || (_cache[13] = __mf_9("div", null, [__mf_9("div", { class: "text-h6 font-weight-medium" }, "整理后上传 OpenList 并联动 SmartStrm"), __mf_9("div", { class: "text-body-2 text-medium-emphasis" }, " OpenList 上传完成后，按任务名触发 SmartStrm 的完整任务 ")], -1)), __mf_11(_component_v_btn, {
						variant: "text",
						onClick: _cache[0] || (_cache[0] = ($event) => emit("close"))
					}, {
						default: __mf_19(() => [..._cache[12] || (_cache[12] = [__mf_10("关闭", -1)])]),
						_: 1
					})]),
					__mf_11(_component_v_alert, {
						class: "mb-5",
						density: "comfortable",
						type: "info",
						variant: "tonal"
					}, {
						default: __mf_19(() => [..._cache[14] || (_cache[14] = [
							__mf_10(" SmartStrm 请求只包含 ", -1),
							__mf_9("code", null, "event: a_task", -1),
							__mf_10(" 和 ", -1),
							__mf_9("code", null, "task.name", -1),
							__mf_10("。每个插件实例只连接一个 Webhook； 多个 SmartStrm 请创建多个插件实例。HTTP 成功仅代表通知被接受，任务执行结果请在 SmartStrm 中查看。 ", -1)
						])]),
						_: 1
					}),
					__mf_11(_component_v_card, {
						class: "mb-5",
						variant: "outlined"
					}, {
						default: __mf_19(() => [__mf_11(_component_v_card_title, { class: "text-subtitle-1" }, {
							default: __mf_19(() => [..._cache[15] || (_cache[15] = [__mf_10("基础设置", -1)])]),
							_: 1
						}), __mf_11(_component_v_card_text, null, {
							default: __mf_19(() => [__mf_11(_component_v_row, { dense: "" }, {
								default: __mf_19(() => [
									__mf_11(_component_v_col, {
										cols: "12",
										sm: "6"
									}, {
										default: __mf_19(() => [__mf_11(_component_v_switch, {
											modelValue: form.enabled,
											"onUpdate:modelValue": _cache[1] || (_cache[1] = ($event) => form.enabled = $event),
											color: "primary",
											density: "comfortable",
											"hide-details": "",
											label: "启用插件"
										}, null, 8, ["modelValue"])]),
										_: 1
									}),
									__mf_11(_component_v_col, {
										cols: "12",
										sm: "6"
									}, {
										default: __mf_19(() => [__mf_9("div", _hoisted_2, [__mf_11(_component_v_switch, {
											modelValue: form.run_once,
											"onUpdate:modelValue": _cache[2] || (_cache[2] = ($event) => form.run_once = $event),
											class: "flex-grow-0",
											color: "warning",
											density: "comfortable",
											"hide-details": "",
											label: "立即运行一次"
										}, null, 8, ["modelValue"]), __mf_11(_component_v_btn, {
											loading: verifyingRemote.value,
											color: "primary",
											"prepend-icon": "mdi-magnify",
											size: "small",
											variant: "tonal",
											onClick: verifyRemote
										}, {
											default: __mf_19(() => [..._cache[16] || (_cache[16] = [__mf_10(" 全量校验远端 ", -1)])]),
											_: 1
										}, 8, ["loading"])]), _cache[17] || (_cache[17] = __mf_9("div", { class: "text-caption text-medium-emphasis mt-1" }, " 立即运行只处理本地记录未命中的新增或变化文件，运行后开关会自动复位；全量校验忽略本地记录， 按已保存的启用规则核对远端并补传缺失文件，可能耗时较长。 ", -1))]),
										_: 1
									}),
									__mf_11(_component_v_col, { cols: "12" }, {
										default: __mf_19(() => [__mf_11(_component_v_switch, {
											modelValue: form.notify_summary,
											"onUpdate:modelValue": _cache[3] || (_cache[3] = ($event) => form.notify_summary = $event),
											color: "primary",
											density: "comfortable",
											"hide-details": "",
											label: "上传任务完成后发送汇总通知"
										}, null, 8, ["modelValue"]), _cache[18] || (_cache[18] = __mf_9("div", { class: "text-caption text-medium-emphasis mt-1" }, " 通过 MoviePilot 已配置的通知渠道发送规则、结果、文件数量、错误和已排队的 SmartStrm 任务。 ", -1))]),
										_: 1
									}),
									__mf_11(_component_v_col, { cols: "12" }, {
										default: __mf_19(() => [__mf_11(_component_v_text_field, {
											modelValue: form.webhook_url,
											"onUpdate:modelValue": _cache[4] || (_cache[4] = ($event) => form.webhook_url = $event),
											"append-inner-icon": showWebhook.value ? "mdi-eye-off" : "mdi-eye",
											type: showWebhook.value ? "text" : "password",
											autocomplete: "new-password",
											density: "comfortable",
											hint: "地址路径包含访问令牌，请从 SmartStrm 系统设置 → Webhook 获取，勿分享给他人",
											label: "SmartStrm Webhook 地址",
											"persistent-hint": "",
											variant: "outlined",
											"onClick:appendInner": _cache[5] || (_cache[5] = ($event) => showWebhook.value = !showWebhook.value)
										}, null, 8, [
											"modelValue",
											"append-inner-icon",
											"type"
										])]),
										_: 1
									}),
									__mf_11(_component_v_col, {
										cols: "12",
										sm: "4"
									}, {
										default: __mf_19(() => [__mf_11(_component_v_text_field, {
											modelValue: form.smartstrm_delay,
											"onUpdate:modelValue": _cache[6] || (_cache[6] = ($event) => form.smartstrm_delay = $event),
											modelModifiers: { number: true },
											density: "comfortable",
											hint: "上传完成后在本地等待多久再通知 SmartStrm，0 表示立即",
											label: "SmartStrm 触发延时",
											min: "0",
											"persistent-hint": "",
											suffix: "秒",
											type: "number",
											variant: "outlined"
										}, null, 8, ["modelValue"])]),
										_: 1
									}),
									__mf_11(_component_v_col, {
										cols: "12",
										sm: "4"
									}, {
										default: __mf_19(() => [__mf_11(_component_v_text_field, {
											modelValue: form.merge_delay,
											"onUpdate:modelValue": _cache[7] || (_cache[7] = ($event) => form.merge_delay = $event),
											modelModifiers: { number: true },
											density: "comfortable",
											label: "合并等待",
											min: "0",
											suffix: "秒",
											type: "number",
											variant: "outlined"
										}, null, 8, ["modelValue"])]),
										_: 1
									}),
									__mf_11(_component_v_col, {
										cols: "12",
										sm: "4"
									}, {
										default: __mf_19(() => [__mf_11(_component_v_text_field, {
											modelValue: form.max_retries,
											"onUpdate:modelValue": _cache[8] || (_cache[8] = ($event) => form.max_retries = $event),
											modelModifiers: { number: true },
											density: "comfortable",
											label: "上传失败重试",
											min: "0",
											suffix: "次",
											type: "number",
											variant: "outlined"
										}, null, 8, ["modelValue"])]),
										_: 1
									}),
									__mf_11(_component_v_col, {
										cols: "12",
										sm: "4"
									}, {
										default: __mf_19(() => [__mf_11(_component_v_text_field, {
											modelValue: form.retry_interval,
											"onUpdate:modelValue": _cache[9] || (_cache[9] = ($event) => form.retry_interval = $event),
											modelModifiers: { number: true },
											density: "comfortable",
											label: "上传重试间隔",
											min: "0",
											suffix: "秒",
											type: "number",
											variant: "outlined"
										}, null, 8, ["modelValue"])]),
										_: 1
									})
								]),
								_: 1
							})]),
							_: 1
						})]),
						_: 1
					}),
					__mf_9("div", _hoisted_3, [__mf_9("div", null, [_cache[19] || (_cache[19] = __mf_9("div", { class: "text-subtitle-1 font-weight-medium" }, "上传规则", -1)), __mf_9("div", _hoisted_4, __mf_3(form.rules.filter((rule) => rule.enabled).length) + "/" + __mf_3(form.rules.length) + " 条启用 ", 1)]), __mf_11(_component_v_btn, {
						color: "primary",
						"prepend-icon": "mdi-plus",
						variant: "tonal",
						onClick: addRule
					}, {
						default: __mf_19(() => [..._cache[20] || (_cache[20] = [__mf_10("新增规则", -1)])]),
						_: 1
					})]),
					localError.value ? (__mf_16(), __mf_6(_component_v_alert, {
						key: 0,
						class: "mb-4",
						density: "comfortable",
						type: "error",
						variant: "tonal"
					}, {
						default: __mf_19(() => [__mf_10(__mf_3(localError.value), 1)]),
						_: 1
					})) : __mf_7("", true),
					!form.rules.length ? (__mf_16(), __mf_6(_component_v_alert, {
						key: 1,
						density: "comfortable",
						type: "warning",
						variant: "tonal"
					}, {
						default: __mf_19(() => [..._cache[21] || (_cache[21] = [__mf_10(" 当前没有上传规则，插件启用后不会上传，也不会通知 SmartStrm。 ", -1)])]),
						_: 1
					})) : (__mf_16(), __mf_6(_component_v_expansion_panels, {
						key: 2,
						modelValue: expandedRules.value,
						"onUpdate:modelValue": _cache[10] || (_cache[10] = ($event) => expandedRules.value = $event),
						multiple: "",
						variant: "accordion"
					}, {
						default: __mf_19(() => [(__mf_16(true), __mf_8(__mf_4, null, __mf_17(form.rules, (rule, index) => {
							return __mf_16(), __mf_6(_component_v_expansion_panel, {
								key: rule.id || index,
								value: rule.id || index,
								class: "mb-3 border rounded",
								elevation: "0"
							}, {
								default: __mf_19(() => [__mf_11(_component_v_expansion_panel_title, null, {
									default: __mf_19(() => [__mf_9("div", _hoisted_5, [
										__mf_11(_component_v_icon, {
											color: rule.enabled ? "primary" : "disabled",
											size: "small"
										}, {
											default: __mf_19(() => [__mf_10(__mf_3(rule.enabled ? "mdi-check-circle" : "mdi-pause-circle-outline"), 1)]),
											_: 2
										}, 1032, ["color"]),
										__mf_9("span", _hoisted_6, __mf_3(rule.name || `规则 ${index + 1}`), 1),
										__mf_9("span", _hoisted_7, __mf_3(rule.media_dir || "未设置媒体库目录"), 1),
										rule.smartstrm_tasks?.length ? (__mf_16(), __mf_6(_component_v_chip, {
											key: 0,
											size: "x-small",
											variant: "tonal"
										}, {
											default: __mf_19(() => [__mf_10(" SmartStrm × " + __mf_3(rule.smartstrm_tasks.length), 1)]),
											_: 2
										}, 1024)) : __mf_7("", true)
									])]),
									_: 2
								}, 1024), __mf_11(_component_v_expansion_panel_text, null, {
									default: __mf_19(() => [
										__mf_11(_component_v_row, { dense: "" }, {
											default: __mf_19(() => [
												__mf_11(_component_v_col, {
													cols: "12",
													sm: "8"
												}, {
													default: __mf_19(() => [__mf_11(_component_v_text_field, {
														modelValue: rule.name,
														"onUpdate:modelValue": ($event) => rule.name = $event,
														density: "comfortable",
														label: "规则名称",
														variant: "outlined"
													}, null, 8, ["modelValue", "onUpdate:modelValue"])]),
													_: 2
												}, 1024),
												__mf_11(_component_v_col, {
													cols: "12",
													sm: "4",
													class: "d-flex align-center"
												}, {
													default: __mf_19(() => [__mf_11(_component_v_switch, {
														modelValue: rule.enabled,
														"onUpdate:modelValue": ($event) => rule.enabled = $event,
														color: "primary",
														density: "comfortable",
														"hide-details": "",
														label: "启用规则"
													}, null, 8, ["modelValue", "onUpdate:modelValue"])]),
													_: 2
												}, 1024),
												__mf_11(_component_v_col, {
													cols: "12",
													sm: "5"
												}, {
													default: __mf_19(() => [__mf_11(_component_v_select, {
														modelValue: rule.storage_id,
														"onUpdate:modelValue": ($event) => rule.storage_id = $event,
														items: storageItems.value,
														loading: loadingStorages.value,
														density: "comfortable",
														hint: "按已保存的存储实例 ID 上传，不自动切换其他账号",
														"item-title": "name",
														"item-value": "id",
														label: "OpenList 存储实例",
														"persistent-hint": "",
														variant: "outlined"
													}, {
														item: __mf_19(({ props: itemProps, item }) => [__mf_11(_component_v_list_item, __mf_13({ ref_for: true }, itemProps, { subtitle: storageRaw(item).type }), {
															append: __mf_19(() => [storageRaw(item).configured ? (__mf_16(), __mf_6(_component_v_chip, {
																key: 0,
																color: "success",
																size: "x-small",
																variant: "tonal"
															}, {
																default: __mf_19(() => [..._cache[22] || (_cache[22] = [__mf_10("已配置", -1)])]),
																_: 1
															})) : (__mf_16(), __mf_6(_component_v_chip, {
																key: 1,
																color: "warning",
																size: "x-small",
																variant: "tonal"
															}, {
																default: __mf_19(() => [..._cache[23] || (_cache[23] = [__mf_10("缺少地址或登录凭据", -1)])]),
																_: 1
															}))]),
															_: 2
														}, 1040, ["subtitle"])]),
														_: 1
													}, 8, [
														"modelValue",
														"onUpdate:modelValue",
														"items",
														"loading"
													])]),
													_: 2
												}, 1024),
												__mf_11(_component_v_col, {
													cols: "12",
													sm: "7"
												}, {
													default: __mf_19(() => [__mf_11(_component_v_text_field, {
														modelValue: rule.target_dir,
														"onUpdate:modelValue": ($event) => rule.target_dir = $event,
														density: "comfortable",
														hint: "相对于所选 OpenList 存储的远端根目录",
														label: "OpenList 目标目录",
														"persistent-hint": "",
														placeholder: "/MoviePilot/Movies",
														variant: "outlined"
													}, null, 8, ["modelValue", "onUpdate:modelValue"])]),
													_: 2
												}, 1024),
												__mf_11(_component_v_col, { cols: "12" }, {
													default: __mf_19(() => [__mf_11(_component_v_text_field, {
														modelValue: rule.media_dir,
														"onUpdate:modelValue": ($event) => rule.media_dir = $event,
														density: "comfortable",
														hint: "MoviePilot 宿主机能够读取的本地媒体库绝对路径",
														label: "本地媒体库目录",
														"persistent-hint": "",
														placeholder: "/media/movies",
														variant: "outlined"
													}, null, 8, ["modelValue", "onUpdate:modelValue"])]),
													_: 2
												}, 1024),
												__mf_11(_component_v_col, {
													cols: "12",
													sm: "4"
												}, {
													default: __mf_19(() => [__mf_11(_component_v_select, {
														modelValue: rule.overwrite,
														"onUpdate:modelValue": ($event) => rule.overwrite = $event,
														items: overwriteOptions,
														density: "comfortable",
														label: "已存在时",
														"item-title": "title",
														"item-value": "value",
														variant: "outlined"
													}, null, 8, ["modelValue", "onUpdate:modelValue"])]),
													_: 2
												}, 1024),
												__mf_11(_component_v_col, {
													cols: "12",
													sm: "4"
												}, {
													default: __mf_19(() => [__mf_11(_component_v_text_field, {
														modelValue: rule.api_interval,
														"onUpdate:modelValue": ($event) => rule.api_interval = $event,
														modelModifiers: { number: true },
														density: "comfortable",
														label: "上传请求间隔",
														min: "0",
														suffix: "秒",
														type: "number",
														variant: "outlined"
													}, null, 8, ["modelValue", "onUpdate:modelValue"])]),
													_: 2
												}, 1024),
												__mf_11(_component_v_col, {
													cols: "12",
													sm: "4"
												}, {
													default: __mf_19(() => [__mf_11(_component_v_text_field, {
														modelValue: rule.exclude_exts,
														"onUpdate:modelValue": ($event) => rule.exclude_exts = $event,
														density: "comfortable",
														hint: "逗号分隔",
														label: "排除后缀",
														"persistent-hint": "",
														variant: "outlined"
													}, null, 8, ["modelValue", "onUpdate:modelValue"])]),
													_: 2
												}, 1024),
												__mf_11(_component_v_col, {
													cols: "12",
													sm: "6"
												}, {
													default: __mf_19(() => [__mf_11(_component_v_switch, {
														modelValue: rule.include_scraping,
														"onUpdate:modelValue": ($event) => rule.include_scraping = $event,
														color: "primary",
														density: "comfortable",
														"hide-details": "",
														label: "同步刮削文件"
													}, null, 8, ["modelValue", "onUpdate:modelValue"])]),
													_: 2
												}, 1024)
											]),
											_: 2
										}, 1024),
										__mf_11(_component_v_divider, { class: "my-5" }),
										_cache[26] || (_cache[26] = __mf_9("div", { class: "text-subtitle-2 mb-2" }, "上传完成后的 SmartStrm 联动", -1)),
										_cache[27] || (_cache[27] = __mf_9("div", { class: "text-body-2 text-medium-emphasis mb-4" }, " 填写 SmartStrm 中已存在的任务名。每个任务名分别发送最小请求并触发整个任务，不限定子目录，也不覆盖任务配置。 ", -1)),
										__mf_11(_component_v_row, { dense: "" }, {
											default: __mf_19(() => [__mf_11(_component_v_col, { cols: "12" }, {
												default: __mf_19(() => [__mf_11(_component_v_combobox, {
													modelValue: rule.smartstrm_tasks,
													"onUpdate:modelValue": ($event) => rule.smartstrm_tasks = $event,
													chips: "",
													"closable-chips": "",
													density: "comfortable",
													hint: "输入任务名后按回车；任务名须与 SmartStrm 中完全一致",
													label: "SmartStrm 任务名",
													multiple: "",
													"persistent-hint": "",
													variant: "outlined"
												}, null, 8, ["modelValue", "onUpdate:modelValue"])]),
												_: 2
											}, 1024), __mf_11(_component_v_col, { cols: "12" }, {
												default: __mf_19(() => [__mf_11(_component_v_switch, {
													modelValue: rule.smartstrm_on_skipped,
													"onUpdate:modelValue": ($event) => rule.smartstrm_on_skipped = $event,
													color: "primary",
													density: "comfortable",
													"hide-details": "",
													label: "远端文件已存在、没有实际新上传时也触发（默认关闭）"
												}, null, 8, ["modelValue", "onUpdate:modelValue"])]),
												_: 2
											}, 1024)]),
											_: 2
										}, 1024),
										__mf_9("div", _hoisted_8, [__mf_11(_component_v_btn, {
											size: "small",
											variant: "text",
											"prepend-icon": "mdi-content-copy",
											onClick: ($event) => cloneRule(rule)
										}, {
											default: __mf_19(() => [..._cache[24] || (_cache[24] = [__mf_10("复制规则", -1)])]),
											_: 1
										}, 8, ["onClick"]), __mf_11(_component_v_btn, {
											color: "error",
											size: "small",
											variant: "text",
											"prepend-icon": "mdi-delete-outline",
											onClick: ($event) => removeRule(index)
										}, {
											default: __mf_19(() => [..._cache[25] || (_cache[25] = [__mf_10("删除规则", -1)])]),
											_: 1
										}, 8, ["onClick"])])
									]),
									_: 2
								}, 1024)]),
								_: 2
							}, 1032, ["value"]);
						}), 128))]),
						_: 1
					}, 8, ["modelValue"])),
					__mf_9("div", _hoisted_9, [__mf_11(_component_v_btn, {
						variant: "text",
						onClick: _cache[11] || (_cache[11] = ($event) => emit("close"))
					}, {
						default: __mf_19(() => [..._cache[28] || (_cache[28] = [__mf_10("取消", -1)])]),
						_: 1
					}), __mf_11(_component_v_btn, {
						color: "primary",
						"prepend-icon": "mdi-content-save-outline",
						onClick: saveConfig
					}, {
						default: __mf_19(() => [..._cache[29] || (_cache[29] = [__mf_10("保存配置", -1)])]),
						_: 1
					})])
				]),
				_: 1
			});
		};
	}
}, [["__scopeId", "data-v-709afa42"]]);
export { Config_default as t };
