export interface DockedObjectGroup {
    label: string;
    satelliteIds: readonly string[];
    source: string;
    startEpoch: number;
    endEpoch: number;
}

// No documented docking interval is bundled. Catalog names do not prove attachment.
export const DOCKED_OBJECT_GROUPS: readonly DockedObjectGroup[] = [];

export function isDockedPair(a: string, b: string, start: number, end: number,
    groups = DOCKED_OBJECT_GROUPS): boolean {
    return a !== b && groups.some((group) => group.source.trim().length > 0
        && group.startEpoch <= start && group.endEpoch >= end
        && group.satelliteIds.includes(a) && group.satelliteIds.includes(b));
}
