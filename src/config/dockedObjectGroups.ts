// src/config/dockedObjectGroups.ts

/**
 * Known clusters of satellites that are PERMANENTLY physically
 * co-located (docked, bolted, or otherwise rigidly attached) and
 * therefore must never be evaluated as a conjunction pair, regardless
 * of what their independently-tracked TLEs/RK4 propagation say.
 *
 * WHY THIS EXISTS: objects like ISS modules (Zarya, Nauka, Poisk, ...)
 * each carry their own NORAD catalog ID and TLE — assigned when each
 * module launched separately — but once docked they move as a single
 * rigid structure, permanently a few meters apart. This is NOT a
 * detection error and NOT fixable by better propagation accuracy: the
 * TLEs correctly describe objects that really are that close, forever.
 * Left unfiltered, every docked pair produces a PREDICTED/ACTIVE
 * conjunction that never resolves to COMPLETED in any meaningful sense,
 * since miss distance never meaningfully changes.
 *
 * This mirrors standard operational practice — CSpOC and other real
 * conjunction-screening systems exclude known co-located clusters
 * before screening for exactly this reason. Citable as a legitimate
 * design decision in the paper, not a workaround.
 *
 * MAINTENANCE: each group's `satelliteIds` MUST be sourced from your
 * actual live TLE catalog (visible in ConjunctionDrawer cards, e.g.
 * "A: tle-25544") — never guessed or hardcoded from memory. Verify the
 * IDs currently in Q-LEOGuard's `stations` TLE group before filling
 * these in; placeholder IDs below MUST be replaced.
 */

export interface DockedObjectGroup {
    /** Human-readable label for this cluster, used only in comments/debugging. */
    label: string;
    /** Satellite catalog IDs (Satellite.id, e.g. "tle-25544") belonging to this rigid structure. */
    satelliteIds: string[];
}

/**
 * TODO(Hemal): replace placeholder IDs with the real NORAD/TLE IDs from
 * your `stations` group before relying on this filter. Cross-check
 * against Celestrak's `stations` group output or your own drawer cards.
 */
export const DOCKED_OBJECT_GROUPS: DockedObjectGroup[] = [
    {
        label: 'ISS (Zarya / Nauka / Poisk / other docked modules)',
        satelliteIds: [
            // 'tle-25544', // ISS (ZARYA) — verify against your catalog
            // 'tle-XXXXX', // Nauka — verify against your catalog
            // 'tle-XXXXX', // Poisk — verify against your catalog
        ],
    },
    // Add further known rigid clusters here as they're identified —
    // e.g. any other multi-module station in your `stations` TLE group.
];

/**
 * Precomputed lookup: satelliteId -> group index, built once at module
 * load rather than re-scanning DOCKED_OBJECT_GROUPS on every pair check
 * (this runs inside the Stage 1 coarse filter's O(n log n) sweep, so it
 * must stay cheap per-pair).
 */
const idToGroupIndex: Map<string, number> = new Map();
DOCKED_OBJECT_GROUPS.forEach((group, index) => {
    for (const id of group.satelliteIds) {
        idToGroupIndex.set(id, index);
    }
});

/**
 * Returns true if satA and satB are known to be permanently co-located
 * (same docked group) and should therefore be excluded from conjunction
 * evaluation entirely.
 *
 * @param satelliteAId Satellite.id of the first object in the pair
 * @param satelliteBId Satellite.id of the second object in the pair
 */
export function isDockedPair(satelliteAId: string, satelliteBId: string): boolean {
    if (satelliteAId === satelliteBId) return false;

    const groupA = idToGroupIndex.get(satelliteAId);
    if (groupA === undefined) return false;

    const groupB = idToGroupIndex.get(satelliteBId);
    if (groupB === undefined) return false;

    return groupA === groupB;
}