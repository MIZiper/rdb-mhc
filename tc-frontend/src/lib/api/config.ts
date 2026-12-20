export interface AppConfig {
    kc_url?: string;
    kc_realm?: string;
    kc_client_id?: string;
    auth_disabled?: boolean;
    tags?: {
        mode?: string;
        hierarchy?: boolean;
    };
    metahub?: {
        ui_url?: string;
        client?: string;
    };
    [key: string]: unknown;
}

export async function fetchAppConfig(): Promise<AppConfig> {
    const res = await fetch("/api/config");
    if (!res.ok) throw new Error("Failed to load configuration");
    return (await res.json()) as AppConfig;
}
