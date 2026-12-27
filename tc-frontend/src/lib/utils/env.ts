type RuntimeWindow = Window & {
    __RUNTIME_CONFIG__?: Record<string, string | undefined>;
};

/** Read a value from the runtime config injected at container start. */
export const getConfig = (key: string): string | undefined => {
    const runtimeConfig = (window as RuntimeWindow).__RUNTIME_CONFIG__;
    if (runtimeConfig) {
        return runtimeConfig[key];
    }
    console.warn(`Runtime config for "${key}" not found.`);
    return undefined;
};
