/** RDB-specific visual helpers. */

function hashString(value: string): number {
    let hash = 0;
    for (let i = 0; i < value.length; i++) {
        hash = (hash << 5) - hash + value.charCodeAt(i);
        hash |= 0;
    }
    return Math.abs(hash);
}

/** Stable, hash-derived color for a data type. */
export function typeColor(dataType: string): string {
    const key = dataType.split(".")[0] || dataType;
    return `hsl(${hashString(key) % 360} 65% 45%)`;
}

export function sourceSystemLabel(system: string | null | undefined): string {
    switch (system) {
        case "dac_web": return "DAC Web";
        case "tpl": return "TPL";
        case "windchill": return "WindChill";
        default: return system || "external";
    }
}
