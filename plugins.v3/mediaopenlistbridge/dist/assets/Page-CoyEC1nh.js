import { _ as __mf_5, a as __mf_11, b as __mf_8, c as __mf_14, d as __mf_17, f as __mf_18, g as __mf_4, h as __mf_3, i as __mf_10, l as __mf_15, m as __mf_2, o as __mf_12, p as __mf_19, t as _plugin_vue_export_helper_default, u as __mf_16, v as __mf_6, x as __mf_9, y as __mf_7 } from "./_plugin-vue_export-helper-YRvka41m.js";
// src/Page.vue
var _hoisted_1 = { class: "d-flex justify-space-between align-start flex-wrap ga-3 mb-5" };
var _hoisted_2 = { class: "d-flex flex-wrap ga-2" };
var _hoisted_3 = { class: "text-h5" };
var _hoisted_4 = { class: "text-h5" };
var _hoisted_5 = { class: "text-h5" };
var _hoisted_6 = { class: "text-h5" };
var _hoisted_7 = { key: 1 };
var _hoisted_8 = {
	key: 1,
	class: "mob-table-wrap"
};
var _hoisted_9 = { class: "mob-name-cell" };
var _hoisted_10 = { class: "font-weight-medium" };
var _hoisted_11 = { class: "text-caption text-medium-emphasis" };
var _hoisted_12 = { class: "text-caption text-error" };
var _hoisted_13 = { class: "text-caption text-medium-emphasis" };
var _hoisted_14 = { class: "text-caption" };
var _hoisted_15 = { class: "text-caption text-medium-emphasis" };
var _hoisted_16 = { class: "d-flex flex-wrap ga-1" };
var _hoisted_17 = {
	key: 2,
	class: "d-flex justify-end align-center ga-2 mt-4"
};
var _hoisted_18 = { class: "text-caption" };
var _hoisted_19 = { key: 2 };
var _hoisted_20 = {
	key: 1,
	class: "mob-table-wrap"
};
var _hoisted_21 = { class: "mob-name-cell" };
var _hoisted_22 = { class: "font-weight-medium" };
var _hoisted_23 = { class: "text-caption text-medium-emphasis" };
var _hoisted_24 = {
	key: 0,
	class: "text-caption text-medium-emphasis"
};
var _hoisted_25 = { class: "text-caption" };
var _hoisted_26 = {
	key: 0,
	class: "text-caption text-success"
};
var _hoisted_27 = { class: "mob-name-cell" };
var _hoisted_28 = { class: "text-caption" };
var _hoisted_29 = {
	key: 0,
	class: "text-caption text-medium-emphasis"
};
var _hoisted_30 = {
	key: 2,
	class: "d-flex justify-end align-center ga-2 mt-4"
};
var _hoisted_31 = { class: "text-caption" };
var _hoisted_32 = { class: "text-subtitle-1" };
var _hoisted_33 = { class: "d-flex flex-wrap ga-2 mb-4" };
var _hoisted_34 = { class: "text-body-2 mb-1" };
var _hoisted_35 = { class: "text-body-2 mb-1" };
var _hoisted_36 = {
	key: 0,
	class: "text-body-2 text-error mb-3"
};
var _hoisted_37 = { class: "mob-table-wrap" };
var _hoisted_38 = { class: "mob-path-cell" };
var _hoisted_39 = { class: "mob-path-cell" };
var _hoisted_40 = { class: "mob-path-cell" };
var TASK_PAGE_SIZE = 10;
var DELIVERY_PAGE_SIZE = 20;
var POLL_INTERVAL_MS = 3e3;
var Page_default = /*#__PURE__*/ _plugin_vue_export_helper_default({
	__name: "Page",
	props: {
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
		},
		page: {
			type: [Object, Array],
			default: () => ({})
		},
		config: {
			type: [Object, Array],
			default: () => []
		}
	},
	emits: [
		"action",
		"close",
		"switch"
	],
	setup(__props, { emit: __emit }) {
		const props = __props;
		const emit = __emit;
		const hostConfirm = __mf_12("moviepilot:confirm", null);
		const hostToast = __mf_12("moviepilot:toast", null);
		const effectivePluginId = () => props.pluginId || "MediaOpenListBridge";
		const apiPath = (path) => `plugin/${effectivePluginId()}${path}`;
		const tab = __mf_2("tasks");
		const loading = __mf_2(false);
		const actionLoading = __mf_2("");
		const errorMessage = __mf_2("");
		const tasks = __mf_2([]);
		const taskPage = __mf_2(1);
		const taskTotal = __mf_2(0);
		const taskFailed = __mf_2(0);
		const taskActive = __mf_2(0);
		const deliveries = __mf_2([]);
		const deliveryPage = __mf_2(1);
		const deliveryTotal = __mf_2(0);
		const deliveryFailed = __mf_2(0);
		const deliveryPending = __mf_2(0);
		const deliveryUnknown = __mf_2(0);
		const selectedTask = __mf_2(null);
		const detailOpen = __mf_2(false);
		let pollHandle = null;
		const taskPageCount = __mf_5(() => Math.max(1, Math.ceil(taskTotal.value / TASK_PAGE_SIZE)));
		const deliveryPageCount = __mf_5(() => Math.max(1, Math.ceil(deliveryTotal.value / DELIVERY_PAGE_SIZE)));
		const taskStatuses = {
			pending: {
				text: "等待中",
				color: "grey"
			},
			running: {
				text: "上传中",
				color: "primary"
			},
			success: {
				text: "成功",
				color: "success"
			},
			failed: {
				text: "失败",
				color: "error"
			},
			skipped: {
				text: "已跳过",
				color: "warning"
			},
			cancelled: {
				text: "已取消",
				color: "grey"
			}
		};
		const deliveryStatuses = {
			pending: {
				text: "等待发送",
				color: "grey"
			},
			sending: {
				text: "发送中",
				color: "primary"
			},
			retry_wait: {
				text: "等待重试",
				color: "warning"
			},
			notified: {
				text: "通知已接受",
				color: "success"
			},
			failed: {
				text: "通知失败",
				color: "error"
			},
			unknown: {
				text: "结果未知",
				color: "warning"
			},
			cancelled: {
				text: "已取消",
				color: "grey"
			}
		};
		const taskStatus = (value) => taskStatuses[value] || {
			text: value || "未知",
			color: "grey"
		};
		const deliveryStatus = (value) => deliveryStatuses[value] || {
			text: value || "未知",
			color: "grey"
		};
		const formatTime = (value) => {
			if (!value) return "-";
			const date = new Date(value);
			if (Number.isNaN(date.getTime())) return String(value).replace("T", " ");
			return date.toLocaleString("zh-CN", { hour12: false });
		};
		const errorSummary = (value, limit = 110) => {
			const text = String(value || "");
			return text.length > limit ? `${text.slice(0, limit)}…` : text || "-";
		};
		const callApi = async (method, path, data) => {
			if (!props.api || typeof props.api[method] !== "function") return null;
			const options = { feedback: "silent" };
			if (method === "get") return props.api.get(path, options);
			return props.api.post(path, data ?? {}, options);
		};
		const loadTasks = async () => {
			const response = await callApi("get", apiPath(`/tasks?page=${taskPage.value}&page_size=${TASK_PAGE_SIZE}`));
			if (!response?.success) {
				errorMessage.value = response?.message || "加载上传任务失败";
				return;
			}
			const data = response.data || {};
			tasks.value = data.items || [];
			taskTotal.value = Number(data.total) || 0;
			taskFailed.value = Number(data.failed_total) || 0;
			taskActive.value = Number(data.active_total) || 0;
			taskPage.value = Number(data.page) || taskPage.value;
			if (taskTotal.value && taskPage.value > taskPageCount.value) taskPage.value = taskPageCount.value;
		};
		const loadDeliveries = async () => {
			const response = await callApi("get", apiPath(`/deliveries?page=${deliveryPage.value}&page_size=${DELIVERY_PAGE_SIZE}`));
			if (!response?.success) {
				errorMessage.value = response?.message || "加载 SmartStrm 通知失败";
				return;
			}
			const data = response.data || {};
			deliveries.value = data.items || [];
			deliveryTotal.value = Number(data.total) || 0;
			deliveryFailed.value = Number(data.failed_total) || 0;
			deliveryPending.value = Number(data.pending_total) || 0;
			deliveryUnknown.value = Number(data.unknown_total) || 0;
			deliveryPage.value = Number(data.page) || deliveryPage.value;
			if (deliveryTotal.value && deliveryPage.value > deliveryPageCount.value) deliveryPage.value = deliveryPageCount.value;
		};
		const refreshSelectedTask = async () => {
			const taskId = selectedTask.value?.id;
			if (!detailOpen.value || !taskId) return;
			const response = await callApi("get", apiPath(`/tasks/${taskId}`));
			if (response?.success && response.data?.task && detailOpen.value && selectedTask.value?.id === taskId) selectedTask.value = response.data.task;
		};
		const loadAll = async (showSpinner = true) => {
			if (loading.value) return;
			if (showSpinner) loading.value = true;
			errorMessage.value = "";
			try {
				await Promise.all([
					loadTasks(),
					loadDeliveries(),
					refreshSelectedTask()
				]);
				emit("action");
			} catch (error) {
				errorMessage.value = "刷新数据失败，请稍后重试";
			} finally {
				if (showSpinner) loading.value = false;
			}
		};
		const changeTaskPage = async (page) => {
			if (page < 1 || page > taskPageCount.value) return;
			taskPage.value = page;
			await loadAll(false);
		};
		const changeDeliveryPage = async (page) => {
			if (page < 1 || page > deliveryPageCount.value) return;
			deliveryPage.value = page;
			await loadAll(false);
		};
		const showTaskDetail = async (task) => {
			selectedTask.value = task;
			detailOpen.value = true;
			if (!task?.id) return;
			try {
				const response = await callApi("get", apiPath(`/tasks/${task.id}`));
				if (response?.success && response.data?.task && selectedTask.value?.id === task.id) selectedTask.value = response.data.task;
			} catch {}
		};
		const postAction = async (key, path, successMessage) => {
			actionLoading.value = key;
			errorMessage.value = "";
			try {
				const response = await callApi("post", apiPath(path));
				if (!response?.success) {
					errorMessage.value = response?.message || "操作失败";
					hostToast?.error(errorMessage.value);
					return false;
				}
				hostToast?.success(response.message || successMessage);
				await loadAll(false);
				return true;
			} catch (error) {
				errorMessage.value = "操作失败，请稍后重试";
				return false;
			} finally {
				actionLoading.value = "";
			}
		};
		const retryTask = async (task) => {
			if (!task || actionLoading.value) return;
			await postAction(`task:${task.id}`, `/tasks/${task.id}/retry`, "已创建重试任务");
		};
		const rescanTask = async (task) => {
			if (!task || actionLoading.value) return;
			await postAction(`task:${task.id}`, `/tasks/${task.id}/rescan`, "已创建扫描任务");
		};
		const retryDelivery = async (delivery) => {
			if (!delivery || actionLoading.value) return;
			if (!(hostConfirm ? await hostConfirm({
				type: "warn",
				title: "重新通知 SmartStrm",
				content: `将再次按任务名触发“${delivery.task_name}”。重复发送可能导致任务再次执行，确认继续吗？`,
				confirmText: "重新通知",
				cancelText: "取消"
			}) : globalThis.confirm?.(`将再次触发“${delivery.task_name}”，确认继续吗？`))) return;
			await postAction(`delivery:${delivery.id}`, `/deliveries/${delivery.id}/retry`, "已重新排队通知");
		};
		const clearHistory = async () => {
			if (actionLoading.value) return;
			if (!(hostConfirm ? await hostConfirm({
				type: "warn",
				title: "清空终态历史",
				content: "将清空已完成的上传任务和已结束的通知记录，进行中的任务与待发送通知会保留。",
				confirmText: "清空",
				cancelText: "取消"
			}) : globalThis.confirm?.("清空已完成的历史记录？进行中的任务会保留。"))) return;
			actionLoading.value = "clear";
			errorMessage.value = "";
			try {
				const response = await callApi("post", apiPath("/history/clear"));
				if (!response?.success) {
					errorMessage.value = response?.message || "清空历史失败";
					return;
				}
				taskPage.value = 1;
				deliveryPage.value = 1;
				hostToast?.success("终态历史已清空");
				await loadAll(false);
			} catch {
				errorMessage.value = "清空历史失败，请稍后重试";
			} finally {
				actionLoading.value = "";
			}
		};
		__mf_15(async () => {
			await loadAll();
			pollHandle = globalThis.setInterval(() => loadAll(false), POLL_INTERVAL_MS);
		});
		__mf_14(() => {
			if (pollHandle) globalThis.clearInterval(pollHandle);
		});
		return (_ctx, _cache) => {
			const _component_v_btn = __mf_18("v-btn");
			const _component_v_alert = __mf_18("v-alert");
			const _component_v_card_text = __mf_18("v-card-text");
			const _component_v_card = __mf_18("v-card");
			const _component_v_col = __mf_18("v-col");
			const _component_v_row = __mf_18("v-row");
			const _component_v_tab = __mf_18("v-tab");
			const _component_v_tabs = __mf_18("v-tabs");
			const _component_v_chip = __mf_18("v-chip");
			const _component_v_table = __mf_18("v-table");
			const _component_v_card_title = __mf_18("v-card-title");
			const _component_v_card_actions = __mf_18("v-card-actions");
			const _component_v_dialog = __mf_18("v-dialog");
			const _component_v_sheet = __mf_18("v-sheet");
			return __mf_16(), __mf_6(_component_v_sheet, {
				class: "plugin-root mob-page pa-4 pa-sm-6 mx-auto",
				color: "surface",
				"max-width": "1240",
				"min-height": "100%"
			}, {
				default: __mf_19(() => [
					__mf_9("div", _hoisted_1, [_cache[14] || (_cache[14] = __mf_9("div", null, [__mf_9("div", { class: "text-h6 font-weight-medium" }, "整理后上传 OpenList 并联动 SmartStrm"), __mf_9("div", { class: "text-body-2 text-medium-emphasis" }, "上传状态和通知结果分开记录，任务和当前详情每 3 秒自动刷新")], -1)), __mf_9("div", _hoisted_2, [
						__mf_11(_component_v_btn, {
							loading: loading.value,
							"prepend-icon": "mdi-refresh",
							variant: "tonal",
							onClick: _cache[0] || (_cache[0] = ($event) => loadAll(true))
						}, {
							default: __mf_19(() => [..._cache[11] || (_cache[11] = [__mf_10("刷新", -1)])]),
							_: 1
						}, 8, ["loading"]),
						__mf_11(_component_v_btn, {
							color: "error",
							disabled: !!actionLoading.value,
							loading: actionLoading.value === "clear",
							"prepend-icon": "mdi-delete-sweep-outline",
							title: "清空已结束的上传任务与通知历史",
							variant: "tonal",
							onClick: clearHistory
						}, {
							default: __mf_19(() => [..._cache[12] || (_cache[12] = [__mf_10("清空", -1)])]),
							_: 1
						}, 8, ["disabled", "loading"]),
						__mf_11(_component_v_btn, {
							color: "primary",
							"prepend-icon": "mdi-cog-outline",
							variant: "tonal",
							onClick: _cache[1] || (_cache[1] = ($event) => emit("switch"))
						}, {
							default: __mf_19(() => [..._cache[13] || (_cache[13] = [__mf_10("配置", -1)])]),
							_: 1
						})
					])]),
					errorMessage.value ? (__mf_16(), __mf_6(_component_v_alert, {
						key: 0,
						class: "mb-4",
						density: "comfortable",
						type: "error",
						variant: "tonal",
						closable: "",
						"onClick:close": _cache[2] || (_cache[2] = ($event) => errorMessage.value = "")
					}, {
						default: __mf_19(() => [__mf_10(__mf_3(errorMessage.value), 1)]),
						_: 1
					})) : __mf_7("", true),
					__mf_11(_component_v_row, {
						dense: "",
						class: "mb-4"
					}, {
						default: __mf_19(() => [
							__mf_11(_component_v_col, {
								cols: "6",
								sm: "3"
							}, {
								default: __mf_19(() => [__mf_11(_component_v_card, { variant: "tonal" }, {
									default: __mf_19(() => [__mf_11(_component_v_card_text, null, {
										default: __mf_19(() => [_cache[15] || (_cache[15] = __mf_9("div", { class: "text-caption" }, "上传任务", -1)), __mf_9("div", _hoisted_3, __mf_3(taskTotal.value), 1)]),
										_: 1
									})]),
									_: 1
								})]),
								_: 1
							}),
							__mf_11(_component_v_col, {
								cols: "6",
								sm: "3"
							}, {
								default: __mf_19(() => [__mf_11(_component_v_card, { variant: "tonal" }, {
									default: __mf_19(() => [__mf_11(_component_v_card_text, null, {
										default: __mf_19(() => [_cache[16] || (_cache[16] = __mf_9("div", { class: "text-caption" }, "上传失败 / 执行中", -1)), __mf_9("div", _hoisted_4, __mf_3(taskFailed.value) + " / " + __mf_3(taskActive.value), 1)]),
										_: 1
									})]),
									_: 1
								})]),
								_: 1
							}),
							__mf_11(_component_v_col, {
								cols: "6",
								sm: "3"
							}, {
								default: __mf_19(() => [__mf_11(_component_v_card, { variant: "tonal" }, {
									default: __mf_19(() => [__mf_11(_component_v_card_text, null, {
										default: __mf_19(() => [_cache[17] || (_cache[17] = __mf_9("div", { class: "text-caption" }, "通知待处理", -1)), __mf_9("div", _hoisted_5, __mf_3(deliveryPending.value), 1)]),
										_: 1
									})]),
									_: 1
								})]),
								_: 1
							}),
							__mf_11(_component_v_col, {
								cols: "6",
								sm: "3"
							}, {
								default: __mf_19(() => [__mf_11(_component_v_card, { variant: "tonal" }, {
									default: __mf_19(() => [__mf_11(_component_v_card_text, null, {
										default: __mf_19(() => [_cache[18] || (_cache[18] = __mf_9("div", { class: "text-caption" }, "通知失败 / 未知", -1)), __mf_9("div", _hoisted_6, __mf_3(deliveryFailed.value) + " / " + __mf_3(deliveryUnknown.value), 1)]),
										_: 1
									})]),
									_: 1
								})]),
								_: 1
							})
						]),
						_: 1
					}),
					__mf_11(_component_v_tabs, {
						modelValue: tab.value,
						"onUpdate:modelValue": _cache[3] || (_cache[3] = ($event) => tab.value = $event),
						color: "primary",
						class: "mb-4"
					}, {
						default: __mf_19(() => [__mf_11(_component_v_tab, { value: "tasks" }, {
							default: __mf_19(() => [..._cache[19] || (_cache[19] = [__mf_10("上传任务", -1)])]),
							_: 1
						}), __mf_11(_component_v_tab, { value: "deliveries" }, {
							default: __mf_19(() => [..._cache[20] || (_cache[20] = [__mf_10("SmartStrm 通知", -1)])]),
							_: 1
						})]),
						_: 1
					}, 8, ["modelValue"]),
					tab.value === "tasks" ? (__mf_16(), __mf_8("div", _hoisted_7, [!tasks.value.length ? (__mf_16(), __mf_6(_component_v_alert, {
						key: 0,
						density: "comfortable",
						type: "info",
						variant: "tonal"
					}, {
						default: __mf_19(() => [..._cache[21] || (_cache[21] = [__mf_10("暂无上传任务", -1)])]),
						_: 1
					})) : (__mf_16(), __mf_8("div", _hoisted_8, [__mf_11(_component_v_table, {
						density: "comfortable",
						"fixed-header": "",
						hover: ""
					}, {
						default: __mf_19(() => [_cache[25] || (_cache[25] = __mf_9("thead", null, [__mf_9("tr", null, [
							__mf_9("th", null, "名称 / 规则"),
							__mf_9("th", null, "状态"),
							__mf_9("th", null, "文件"),
							__mf_9("th", null, "时间"),
							__mf_9("th", null, "操作")
						])], -1)), __mf_9("tbody", null, [(__mf_16(true), __mf_8(__mf_4, null, __mf_17(tasks.value, (task) => {
							return __mf_16(), __mf_8("tr", { key: task.id }, [
								__mf_9("td", _hoisted_9, [
									__mf_9("div", _hoisted_10, __mf_3(task.display_name || task.id), 1),
									__mf_9("div", _hoisted_11, __mf_3(task.rule_name || "-"), 1),
									__mf_9("div", _hoisted_12, __mf_3(errorSummary(task.error, 90)), 1)
								]),
								__mf_9("td", null, [__mf_11(_component_v_chip, {
									color: taskStatus(task.status).color,
									size: "small",
									variant: "tonal"
								}, {
									default: __mf_19(() => [__mf_10(__mf_3(taskStatus(task.status).text), 1)]),
									_: 2
								}, 1032, ["color"])]),
								__mf_9("td", null, [__mf_9("div", null, __mf_3(task.file_count) + " 个文件", 1), __mf_9("div", _hoisted_13, "成功 " + __mf_3(task.success_count) + " · 跳过 " + __mf_3(task.skipped_count) + " · 失败 " + __mf_3(task.failed_count), 1)]),
								__mf_9("td", null, [__mf_9("div", _hoisted_14, __mf_3(formatTime(task.created_at)), 1), __mf_9("div", _hoisted_15, "结束 " + __mf_3(formatTime(task.finished_at)), 1)]),
								__mf_9("td", null, [__mf_9("div", _hoisted_16, [
									__mf_11(_component_v_btn, {
										size: "small",
										variant: "text",
										onClick: ($event) => showTaskDetail(task)
									}, {
										default: __mf_19(() => [..._cache[22] || (_cache[22] = [__mf_10("详情", -1)])]),
										_: 1
									}, 8, ["onClick"]),
									task.status === "failed" ? (__mf_16(), __mf_6(_component_v_btn, {
										key: 0,
										loading: actionLoading.value === `task:${task.id}`,
										color: "primary",
										size: "small",
										variant: "text",
										onClick: ($event) => retryTask(task)
									}, {
										default: __mf_19(() => [..._cache[23] || (_cache[23] = [__mf_10("重试上传", -1)])]),
										_: 1
									}, 8, ["loading", "onClick"])) : __mf_7("", true),
									!["pending", "running"].includes(task.status) ? (__mf_16(), __mf_6(_component_v_btn, {
										key: 1,
										loading: actionLoading.value === `task:${task.id}`,
										size: "small",
										variant: "text",
										onClick: ($event) => rescanTask(task)
									}, {
										default: __mf_19(() => [..._cache[24] || (_cache[24] = [__mf_10("扫描同步", -1)])]),
										_: 1
									}, 8, ["loading", "onClick"])) : __mf_7("", true)
								])])
							]);
						}), 128))])]),
						_: 1
					})])), taskPageCount.value > 1 ? (__mf_16(), __mf_8("div", _hoisted_17, [
						__mf_11(_component_v_btn, {
							disabled: taskPage.value <= 1,
							icon: "mdi-chevron-left",
							size: "small",
							variant: "text",
							onClick: _cache[4] || (_cache[4] = ($event) => changeTaskPage(taskPage.value - 1))
						}, null, 8, ["disabled"]),
						__mf_9("span", _hoisted_18, __mf_3(taskPage.value) + " / " + __mf_3(taskPageCount.value), 1),
						__mf_11(_component_v_btn, {
							disabled: taskPage.value >= taskPageCount.value,
							icon: "mdi-chevron-right",
							size: "small",
							variant: "text",
							onClick: _cache[5] || (_cache[5] = ($event) => changeTaskPage(taskPage.value + 1))
						}, null, 8, ["disabled"])
					])) : __mf_7("", true)])) : (__mf_16(), __mf_8("div", _hoisted_19, [!deliveries.value.length ? (__mf_16(), __mf_6(_component_v_alert, {
						key: 0,
						density: "comfortable",
						type: "info",
						variant: "tonal"
					}, {
						default: __mf_19(() => [..._cache[26] || (_cache[26] = [__mf_10("暂无 SmartStrm 通知记录", -1)])]),
						_: 1
					})) : (__mf_16(), __mf_8("div", _hoisted_20, [__mf_11(_component_v_table, {
						density: "comfortable",
						"fixed-header": "",
						hover: ""
					}, {
						default: __mf_19(() => [_cache[28] || (_cache[28] = __mf_9("thead", null, [__mf_9("tr", null, [
							__mf_9("th", null, "媒体 / 任务名"),
							__mf_9("th", null, "通知状态"),
							__mf_9("th", null, "尝试次数"),
							__mf_9("th", null, "更新时间"),
							__mf_9("th", null, "说明"),
							__mf_9("th", null, "操作")
						])], -1)), __mf_9("tbody", null, [(__mf_16(true), __mf_8(__mf_4, null, __mf_17(deliveries.value, (delivery) => {
							return __mf_16(), __mf_8("tr", { key: delivery.id }, [
								__mf_9("td", _hoisted_21, [__mf_9("div", _hoisted_22, __mf_3(delivery.display_name || delivery.upload_task_id || "-"), 1), __mf_9("div", _hoisted_23, "SmartStrm 任务：" + __mf_3(delivery.task_name), 1)]),
								__mf_9("td", null, [__mf_11(_component_v_chip, {
									color: deliveryStatus(delivery.status).color,
									size: "small",
									variant: "tonal"
								}, {
									default: __mf_19(() => [__mf_10(__mf_3(deliveryStatus(delivery.status).text), 1)]),
									_: 2
								}, 1032, ["color"])]),
								__mf_9("td", null, [__mf_9("div", null, __mf_3(delivery.attempts) + " 次", 1), delivery.manual_retries ? (__mf_16(), __mf_8("div", _hoisted_24, "人工重新通知 " + __mf_3(delivery.manual_retries) + " 次", 1)) : __mf_7("", true)]),
								__mf_9("td", null, [__mf_9("div", _hoisted_25, __mf_3(formatTime(delivery.updated_at)), 1), delivery.notified_at ? (__mf_16(), __mf_8("div", _hoisted_26, "接受于 " + __mf_3(formatTime(delivery.notified_at)), 1)) : __mf_7("", true)]),
								__mf_9("td", _hoisted_27, [__mf_9("div", _hoisted_28, __mf_3(errorSummary(delivery.error, 100)), 1), delivery.http_status ? (__mf_16(), __mf_8("div", _hoisted_29, "HTTP " + __mf_3(delivery.http_status), 1)) : __mf_7("", true)]),
								__mf_9("td", null, [[
									"failed",
									"unknown",
									"cancelled"
								].includes(delivery.status) ? (__mf_16(), __mf_6(_component_v_btn, {
									key: 0,
									loading: actionLoading.value === `delivery:${delivery.id}`,
									color: "primary",
									size: "small",
									variant: "text",
									onClick: ($event) => retryDelivery(delivery)
								}, {
									default: __mf_19(() => [..._cache[27] || (_cache[27] = [__mf_10("重新通知", -1)])]),
									_: 1
								}, 8, ["loading", "onClick"])) : __mf_7("", true)])
							]);
						}), 128))])]),
						_: 1
					})])), deliveryPageCount.value > 1 ? (__mf_16(), __mf_8("div", _hoisted_30, [
						__mf_11(_component_v_btn, {
							disabled: deliveryPage.value <= 1,
							icon: "mdi-chevron-left",
							size: "small",
							variant: "text",
							onClick: _cache[6] || (_cache[6] = ($event) => changeDeliveryPage(deliveryPage.value - 1))
						}, null, 8, ["disabled"]),
						__mf_9("span", _hoisted_31, __mf_3(deliveryPage.value) + " / " + __mf_3(deliveryPageCount.value), 1),
						__mf_11(_component_v_btn, {
							disabled: deliveryPage.value >= deliveryPageCount.value,
							icon: "mdi-chevron-right",
							size: "small",
							variant: "text",
							onClick: _cache[7] || (_cache[7] = ($event) => changeDeliveryPage(deliveryPage.value + 1))
						}, null, 8, ["disabled"])
					])) : __mf_7("", true)])),
					__mf_11(_component_v_dialog, {
						modelValue: detailOpen.value,
						"onUpdate:modelValue": _cache[10] || (_cache[10] = ($event) => detailOpen.value = $event),
						"max-width": "960"
					}, {
						default: __mf_19(() => [selectedTask.value ? (__mf_16(), __mf_6(_component_v_card, { key: 0 }, {
							default: __mf_19(() => [
								__mf_11(_component_v_card_title, { class: "d-flex align-center justify-space-between ga-4" }, {
									default: __mf_19(() => [__mf_9("span", _hoisted_32, __mf_3(selectedTask.value.display_name || selectedTask.value.id), 1), __mf_11(_component_v_btn, {
										icon: "mdi-close",
										variant: "text",
										onClick: _cache[8] || (_cache[8] = ($event) => detailOpen.value = false)
									})]),
									_: 1
								}),
								__mf_11(_component_v_card_text, null, {
									default: __mf_19(() => [
										__mf_9("div", _hoisted_33, [
											__mf_11(_component_v_chip, {
												color: taskStatus(selectedTask.value.status).color,
												size: "small",
												variant: "tonal"
											}, {
												default: __mf_19(() => [__mf_10(__mf_3(taskStatus(selectedTask.value.status).text), 1)]),
												_: 1
											}, 8, ["color"]),
											__mf_11(_component_v_chip, {
												size: "small",
												variant: "outlined"
											}, {
												default: __mf_19(() => [__mf_10(__mf_3(selectedTask.value.rule_name), 1)]),
												_: 1
											}),
											__mf_11(_component_v_chip, {
												size: "small",
												variant: "outlined"
											}, {
												default: __mf_19(() => [__mf_10(__mf_3(selectedTask.value.storage_id), 1)]),
												_: 1
											})
										]),
										__mf_9("div", _hoisted_34, [_cache[29] || (_cache[29] = __mf_9("strong", null, "本地目录：", -1)), __mf_10(__mf_3(selectedTask.value.source_dir), 1)]),
										__mf_9("div", _hoisted_35, [_cache[30] || (_cache[30] = __mf_9("strong", null, "OpenList 目标：", -1)), __mf_10(__mf_3(selectedTask.value.target_dir), 1)]),
										selectedTask.value.error ? (__mf_16(), __mf_8("div", _hoisted_36, [_cache[31] || (_cache[31] = __mf_9("strong", null, "错误：", -1)), __mf_10(__mf_3(selectedTask.value.error), 1)])) : __mf_7("", true),
										__mf_9("div", _hoisted_37, [__mf_11(_component_v_table, { density: "compact" }, {
											default: __mf_19(() => [_cache[32] || (_cache[32] = __mf_9("thead", null, [__mf_9("tr", null, [
												__mf_9("th", null, "本地文件"),
												__mf_9("th", null, "OpenList 路径"),
												__mf_9("th", null, "状态"),
												__mf_9("th", null, "说明")
											])], -1)), __mf_9("tbody", null, [(__mf_16(true), __mf_8(__mf_4, null, __mf_17(selectedTask.value.files, (file) => {
												return __mf_16(), __mf_8("tr", { key: file.local_path }, [
													__mf_9("td", _hoisted_38, __mf_3(file.local_path), 1),
													__mf_9("td", _hoisted_39, __mf_3(file.remote_path), 1),
													__mf_9("td", null, [__mf_11(_component_v_chip, {
														color: taskStatus(file.status).color,
														size: "x-small",
														variant: "tonal"
													}, {
														default: __mf_19(() => [__mf_10(__mf_3(taskStatus(file.status).text), 1)]),
														_: 2
													}, 1032, ["color"])]),
													__mf_9("td", _hoisted_40, __mf_3(file.message || "-"), 1)
												]);
											}), 128))])]),
											_: 1
										})])
									]),
									_: 1
								}),
								__mf_11(_component_v_card_actions, { class: "justify-end" }, {
									default: __mf_19(() => [__mf_11(_component_v_btn, {
										variant: "text",
										onClick: _cache[9] || (_cache[9] = ($event) => detailOpen.value = false)
									}, {
										default: __mf_19(() => [..._cache[33] || (_cache[33] = [__mf_10("关闭", -1)])]),
										_: 1
									})]),
									_: 1
								})
							]),
							_: 1
						})) : __mf_7("", true)]),
						_: 1
					}, 8, ["modelValue"])
				]),
				_: 1
			});
		};
	}
}, [["__scopeId", "data-v-4d092d7d"]]);
export { Page_default as default };
