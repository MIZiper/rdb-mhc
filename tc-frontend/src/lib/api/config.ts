export interface AppConfig {
    kc_url?: string;
    kc_realm?: string;
    kc_client_id?: string;
    auth_disabled?: boolean;
    user_sub?: string;
    user_name?: string;
    user_roles?: string[];
    tags?: {
        mode?: string;
        hierarchy?: boolean;
    };
    metahub?: {
        ui_url?: string;
        client?: string;
    };
    profile?: string;
    extensions?: string[];
    [key: string]: unknown;
}

let configPromise: Promise<AppConfig> | null = null;

export function fetchAppConfig(): Promise<AppConfig> {
    if (!configPromise) {
        configPromise = fetch("/api/config")
            .then((res) => {
                if (!res.ok) {
                    throw new Error("Failed to load configuration");
                }
                return res.json() as Promise<AppConfig>;
            })
            .catch((error) => {
                configPromise = null;
                throw error;
            });
    }
    return configPromise;
}
