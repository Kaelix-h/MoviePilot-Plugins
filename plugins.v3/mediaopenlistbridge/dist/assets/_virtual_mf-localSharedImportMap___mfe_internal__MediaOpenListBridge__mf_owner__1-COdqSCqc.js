import "./dist-C_Si945e.js";
// \0virtual:mf-localSharedImportMap:__mfe_internal__MediaOpenListBridge__mf_owner__1
var __mfHostOnly = (name) => async () => {
	throw new Error(`[Module Federation] Shared module '${name}' must be provided by host`);
};
var __mfLazyShares = "__MF_LAZY_CONSUME_ONLY_SHARES__";
var __mfIsLazyShare = (name) => Array.isArray(__mfLazyShares) && __mfLazyShares.includes(name);
var __mfConsumeOnly = (name, version, scope, materialize, shareConfig) => ({
	name,
	version,
	scope: [scope],
	loaded: false,
	materialize: materialize && !__mfIsLazyShare(name),
	lazy: __mfIsLazyShare(name),
	eager: shareConfig.eager,
	from: "MediaOpenListBridge",
	canLiveRebind: true,
	get: __mfHostOnly(name),
	shareConfig: {
		...shareConfig,
		import: false
	}
});
var usedShared = {
	"vue": __mfConsumeOnly("vue", "3.5.48", "default", true, {
		singleton: true,
		requiredVersion: false,
		strictVersion: false,
		eager: false
	}),
	"vuetify/styles": __mfConsumeOnly("vuetify/styles", "3.13.8", "default", false, {
		singleton: true,
		requiredVersion: false,
		strictVersion: false,
		eager: false
	}),
	"vuetify": __mfConsumeOnly("vuetify", "3.13.8", "default", false, {
		singleton: true,
		requiredVersion: false,
		strictVersion: false,
		eager: false
	})
};
var usedRemotes = [];
var shareBatches = [
	["vue"],
	["vuetify/styles"],
	["vuetify"]
];
export { shareBatches, usedRemotes, usedShared };
