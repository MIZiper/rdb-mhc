/// <reference types="svelte" />
/// <reference types="vite/client" />

interface RuntimeConfig {
    [key: string]: string | undefined;
}

declare global {
    interface Window {
        __RUNTIME_CONFIG__?: RuntimeConfig;
    }
}

export {};
