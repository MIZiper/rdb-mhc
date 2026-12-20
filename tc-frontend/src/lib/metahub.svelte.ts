import { fetchAppConfig } from "./api/config";

export const metaHubState = $state({
    loaded: false,
    mode: "local",
    uiUrl: "",
});

let loading: Promise<void> | null = null;

export function ensureMetaHubConfig(): Promise<void> {
    if (metaHubState.loaded) return Promise.resolve();
    if (!loading) {
        loading = fetchAppConfig()
            .then((config) => {
                metaHubState.mode = config.tags?.mode ?? "local";
                metaHubState.uiUrl = (config.metahub?.ui_url || "").replace(
                    /\/$/,
                    "",
                );
            })
            .catch(() => {
                metaHubState.mode = "local";
                metaHubState.uiUrl = "";
            })
            .finally(() => {
                metaHubState.loaded = true;
                loading = null;
            });
    }
    return loading;
}

export function metaHubTagUrl(ref?: string | null): string | null {
    if (metaHubState.mode !== "metahub") return null;
    if (!metaHubState.uiUrl || !ref) return null;
    return `${metaHubState.uiUrl}/tags/${encodeURIComponent(ref)}`;
}
