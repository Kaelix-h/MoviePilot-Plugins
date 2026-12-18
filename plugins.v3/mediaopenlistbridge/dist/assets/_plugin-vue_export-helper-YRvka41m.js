// \0virtual:mf:__mfe_internal__MediaOpenListBridge__mf_owner__49822930960507__loadShare__vue__loadShare__.js
var __mfPromiseGlobalKey = "__mf_init__virtual:mf:__mfe_internal__MediaOpenListBridge__mf_owner__49822930960507__mf_v__runtimeInit__mf_v__.js__";
var __mfPromiseState = globalThis[__mfPromiseGlobalKey];
if (!__mfPromiseState) {
	let initResolve, initReject;
	const initPromise = new Promise((re, rj) => {
		initResolve = re;
		initReject = rj;
	});
	__mfPromiseState = globalThis[__mfPromiseGlobalKey] = {
		initPromise,
		initResolve,
		initReject
	};
}
var initPromise = __mfPromiseState.initPromise;
var __mfCacheGlobalKey = "__mf_module_cache__";
globalThis[__mfCacheGlobalKey] ||= {
	share: {},
	remote: {}
};
globalThis[__mfCacheGlobalKey].share ||= {};
globalThis[__mfCacheGlobalKey].remote ||= {};
var __mfModuleCache = globalThis[__mfCacheGlobalKey];
var __mfTrackPendingShareLoad = (promise) => {
	const pendingShareLoads = __mfModuleCache.pendingShareLoads ||= [];
	pendingShareLoads.push(promise);
	const cleanup = () => {
		const index = pendingShareLoads.indexOf(promise);
		if (index !== -1) pendingShareLoads.splice(index, 1);
	};
	promise.then(cleanup, cleanup);
	return promise;
};
for (const __mfShareKey of Object.keys(__mfModuleCache.share)) if (__mfShareKey.startsWith("default:")) {
	const __mfLegacyShareKey = __mfShareKey.slice(8);
	if (__mfModuleCache.share[__mfLegacyShareKey] === void 0) __mfModuleCache.share[__mfLegacyShareKey] = __mfModuleCache.share[__mfShareKey];
} else if (!__mfShareKey.includes(":")) {
	const __mfDefaultShareKey = "default:" + __mfShareKey;
	if (__mfModuleCache.share[__mfDefaultShareKey] === void 0) __mfModuleCache.share[__mfDefaultShareKey] = __mfModuleCache.share[__mfShareKey];
}
var __mfReadSharedCache = (cache, descriptor) => {
	const value = cache[descriptor.canonical];
	if (value !== void 0) return value;
	const aliases = descriptor.aliases || [];
	for (const alias of aliases) {
		if (!Object.prototype.hasOwnProperty.call(cache, alias)) continue;
		const aliasValue = cache[alias];
		if (aliasValue !== void 0) {
			cache[descriptor.canonical] = aliasValue;
			return aliasValue;
		}
	}
};
var __mfSharedCacheListenersKey = Symbol.for("module-federation.shared-cache-listeners");
var __mfGetSharedCacheListeners = (cache) => {
	let listeners = cache[__mfSharedCacheListenersKey];
	if (listeners === void 0) {
		listeners = Object.create(null);
		Object.defineProperty(cache, __mfSharedCacheListenersKey, {
			value: listeners,
			enumerable: false,
			configurable: false,
			writable: false
		});
	}
	return listeners;
};
var __mfSubscribeSharedCache = (cache, descriptor, listener) => {
	const listeners = __mfGetSharedCacheListeners(cache);
	(listeners[descriptor.canonical] ||= /* @__PURE__ */ new Set()).add(listener);
};
var __mf_0;
var __mf_1;
var __mf_2;
var __mf_3;
var __mf_4;
var __mf_5;
var __mf_6;
var __mf_7;
var __mf_8;
var __mf_9;
var __mf_10;
var __mf_11;
var __mf_12;
var __mf_13;
var __mf_14;
var __mf_15;
var __mf_16;
var __mf_17;
var __mf_18;
var __mf_19;
var __mfApplyHostProvidedExports = (exportModule) => {
	__mf_0 = exportModule["createApp"];
	__mf_1 = exportModule["reactive"];
	__mf_2 = exportModule["ref"];
	__mf_3 = exportModule["toDisplayString"];
	__mf_4 = exportModule["Fragment"];
	__mf_5 = exportModule["computed"];
	__mf_6 = exportModule["createBlock"];
	__mf_7 = exportModule["createCommentVNode"];
	__mf_8 = exportModule["createElementBlock"];
	__mf_9 = exportModule["createElementVNode"];
	__mf_10 = exportModule["createTextVNode"];
	__mf_11 = exportModule["createVNode"];
	__mf_12 = exportModule["inject"];
	__mf_13 = exportModule["mergeProps"];
	__mf_14 = exportModule["onBeforeUnmount"];
	__mf_15 = exportModule["onMounted"];
	__mf_16 = exportModule["openBlock"];
	__mf_17 = exportModule["renderList"];
	__mf_18 = exportModule["resolveComponent"];
	__mf_19 = exportModule["withCtx"];
	exportModule.default;
};
var exportModule = __mfReadSharedCache(__mfModuleCache.share, {
	"canonical": "default:vue",
	"aliases": ["vue"]
});
if (exportModule === void 0) {
	__mfSubscribeSharedCache(__mfModuleCache.share, {
		"canonical": "default:vue",
		"aliases": ["vue"]
	}, (mod) => {
		exportModule = mod;
		__mfApplyHostProvidedExports(mod);
	});
	__mfTrackPendingShareLoad(initPromise.then(() => {
		exportModule = __mfReadSharedCache(__mfModuleCache.share, {
			"canonical": "default:vue",
			"aliases": ["vue"]
		});
		if (exportModule === void 0 && typeof __mfPromiseState.loadLazyShares === "function") return __mfPromiseState.loadLazyShares(["vue"]).then(() => {
			exportModule = __mfReadSharedCache(__mfModuleCache.share, {
				"canonical": "default:vue",
				"aliases": ["vue"]
			});
		});
	}).then(() => {
		if (exportModule === void 0) throw new Error("[Module Federation] Shared module vue was imported before federation bootstrap finished.");
		__mfApplyHostProvidedExports(exportModule);
	}));
} else __mfApplyHostProvidedExports(exportModule);
// \0plugin-vue:export-helper
var _plugin_vue_export_helper_default = (sfc, props) => {
	const target = sfc.__vccOpts || sfc;
	for (const [key, val] of props) target[key] = val;
	return target;
};
export { __mf_5 as _, __mf_11 as a, __mf_8 as b, __mf_14 as c, __mf_17 as d, __mf_18 as f, __mf_4 as g, __mf_3 as h, __mf_10 as i, __mf_15 as l, __mf_2 as m, __mf_0 as n, __mf_12 as o, __mf_19 as p, __mf_1 as r, __mf_13 as s, _plugin_vue_export_helper_default as t, __mf_16 as u, __mf_6 as v, __mf_9 as x, __mf_7 as y };
