import Keycloak from "keycloak-js";
import type { AppConfig } from "./types";

export interface AuthUser {
    sub: string;
    name: string;
}

export const auth = $state({
    ready: false,
    authenticated: false,
    authDisabled: false,
    authConfigured: false,
    user: null as AuthUser | null,
    token: null as string | null,
    roles: [] as string[],
    canEdit: false,
    canAdmin: false,
    error: "",
});

let keycloak: Keycloak | null = null;
let initialized = false;

function hasRole(role: string): boolean {
    return auth.roles.includes(role);
}

function applyRoles() {
    auth.canEdit = hasRole("metahub:edit") || hasRole("tap:admin");
    auth.canAdmin = hasRole("tap:admin");
}

function applyKeycloakUser() {
    if (!keycloak || !keycloak.authenticated) {
        auth.authenticated = false;
        auth.user = null;
        auth.token = null;
        auth.roles = [];
        auth.canEdit = false;
        auth.canAdmin = false;
        return;
    }
    const parsed = (keycloak.tokenParsed || {}) as any;
    const resourceAccess = parsed.resource_access as
        | Record<string, { roles?: string[] }>
        | undefined;
    const clientRoles =
        resourceAccess?.[authClientId()]?.roles ?? [];
    const realmRoles = (parsed.realm_access as { roles?: string[] } | undefined)
        ?.roles ?? [];
    auth.roles = Array.from(new Set(clientRoles.concat(realmRoles)));
    auth.authenticated = true;
    auth.user = {
        sub: keycloak.subject || parsed.sub || "",
        name: parsed.name || parsed.preferred_username || keycloak.subject || "",
    };
    auth.token = keycloak.token || null;
    applyRoles();
}

let configuredClientId = "";

function authClientId(): string {
    return configuredClientId;
}

export async function initAuth(): Promise<void> {
    if (initialized) return;
    initialized = true;
    let config: AppConfig;
    try {
        const res = await fetch("/api/config");
        if (!res.ok) throw new Error("Failed to load configuration");
        config = await res.json();
    } catch (e: any) {
        auth.error = e?.message || "Failed to load configuration";
        auth.ready = true;
        return;
    }

    if (config.auth_disabled) {
        auth.authDisabled = true;
        auth.authConfigured = true;
        auth.authenticated = true;
        auth.user = {
            sub: config.user_sub || "dev",
            name: config.user_name || "Developer",
        };
        auth.roles = config.user_roles || [];
        auth.canEdit = config.permissions?.can_edit ?? false;
        auth.canAdmin = config.permissions?.can_admin ?? false;
        auth.ready = true;
        return;
    }

    auth.authConfigured = Boolean(
        config.kc_url && config.kc_realm && config.kc_client_id,
    );
    if (!auth.authConfigured) {
        auth.ready = true;
        return;
    }

    configuredClientId = config.kc_client_id;
    keycloak = new Keycloak({
        url: config.kc_url,
        realm: config.kc_realm,
        clientId: config.kc_client_id,
    });
    keycloak.onTokenExpired = () => {
        keycloak?.updateToken(30).catch(() => {
            keycloak?.logout({ redirectUri: window.location.origin });
        });
    };
    try {
        const authenticated = await keycloak.init({
            onLoad: "check-sso",
            silentCheckSsoRedirectUri:
                window.location.origin + "/silent-check-sso.html",
            checkLoginIframe: false,
        });
        if (authenticated) {
            applyKeycloakUser();
        }
    } catch (e: any) {
        auth.error = e?.message || "Keycloak initialization failed";
    }
    auth.ready = true;
}

export async function getToken(): Promise<string | null> {
    if (auth.authDisabled) return null;
    if (!keycloak || !keycloak.authenticated) return null;
    try {
        await keycloak.updateToken(30);
        auth.token = keycloak.token || null;
        return auth.token;
    } catch {
        return null;
    }
}

export async function authFetch(
    input: RequestInfo | URL,
    init?: RequestInit,
): Promise<Response> {
    const token = await getToken();
    const headers = new Headers(init?.headers);
    if (token) headers.set("Authorization", `Bearer ${token}`);
    return fetch(input, { ...init, headers });
}

export function login(): void {
    if (!keycloak) return;
    keycloak.login({
        redirectUri: window.location.origin + window.location.pathname + window.location.search,
    });
}

export function logout(): void {
    if (!keycloak) return;
    keycloak.logout({ redirectUri: window.location.origin });
}
