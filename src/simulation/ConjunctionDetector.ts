import { add, dot, magnitude, scale, subtract, type Vector3D } from '../core/math/vector';
import type { OrbitalState } from '../models/satellite';

export type Cubic = [Vector3D, Vector3D, Vector3D, Vector3D];
export interface SeparationMinimum {
    fraction: number;
    separation: number;
    speed: number;
    boundary: boolean;
}

export function bezierControls(initial: OrbitalState, final: OrbitalState, dt: number): Cubic {
    return [initial.position, add(initial.position, scale(initial.velocity, dt / 3)),
        subtract(final.position, scale(final.velocity, dt / 3)), final.position];
}

function evaluate(coefficients: number[], x: number): number {
    return coefficients.reduceRight((sum, coefficient) => sum * x + coefficient, 0);
}

/** Derivative roots partition a polynomial into monotone intervals. */
function rootsInUnitInterval(coefficients: number[]): number[] {
    const norm = Math.max(...coefficients.map(Math.abs));
    if (norm === 0) return [];
    const p = coefficients.map((value) => value / norm);
    while (p.length > 1 && Math.abs(p.at(-1)!) < 1e-14) p.pop();
    if (p.length === 1) return [];
    if (p.length === 2) {
        const root = -p[0] / p[1];
        return root > 0 && root < 1 ? [root] : [];
    }
    const partition = [0, ...rootsInUnitInterval(p.slice(1).map((value, i) => value * (i + 1))), 1];
    const roots: number[] = [];
    for (let i = 1; i < partition.length; i++) {
        let low = partition[i - 1];
        let high = partition[i];
        const initialSign = Math.sign(evaluate(p, low));
        if (low > 0 && Math.abs(evaluate(p, low)) < 1e-13) roots.push(low);
        if (initialSign * Math.sign(evaluate(p, high)) >= 0) continue;
        while (high - low > 1e-10) {
            const mid = (low + high) / 2;
            if (Math.sign(evaluate(p, mid)) === initialSign) low = mid;
            else high = mid;
        }
        roots.push((low + high) / 2);
    }
    return roots.sort((a, b) => a - b).filter((root, i, all) => i === 0 || root - all[i - 1] > 1e-8);
}

export function separationMinima(
    first: Cubic, second: Cubic, dt: number, atStart: boolean, atEnd: boolean
): SeparationMinimum[] {
    const [p0, p1, p2, p3] = first.map((point, i) => subtract(point, second[i]));
    const a = scale(subtract(p1, p0), 3);
    const b = scale(add(subtract(p2, scale(p1, 2)), p0), 3);
    const c = add(subtract(p3, p0), scale(subtract(p1, p2), 3));
    const rate = [
        dot(p0, a),
        dot(a, a) + 2 * dot(p0, b),
        3 * (dot(p0, c) + dot(a, b)),
        4 * dot(a, c) + 2 * dot(b, b),
        5 * dot(b, c),
        3 * dot(c, c),
    ];
    const roots = rootsInUnitInterval(rate).filter((u) => u > 1e-8 && u < 1 - 1e-8);
    const partition = [0, ...roots, 1];
    const candidates = roots.filter((_, i) => evaluate(rate, (partition[i] + partition[i + 1]) / 2) < 0
        && evaluate(rate, (partition[i + 1] + partition[i + 2]) / 2) > 0);
    if (atStart && evaluate(rate, partition[1] / 2) >= 0) candidates.unshift(0);
    const endRate = evaluate(rate, 1);
    const beforeEnd = evaluate(rate, (partition.at(-2)! + 1) / 2);
    const scaleRate = Math.max(...rate.map(Math.abs));
    // A smooth minimum landing at a sample knot belongs to the preceding segment.
    const knotMinimum = beforeEnd < 0 && Math.abs(endRate) <= 1e-10 * scaleRate
        && rate.slice(1).reduce((sum, value, i) => sum + value * (i + 1), 0) > 0;
    if (knotMinimum || (atEnd && beforeEnd < 0 && endRate <= 1e-10 * scaleRate)) candidates.push(1);
    return candidates.map((u) => {
        const r = add(p0, scale(add(a, scale(add(b, scale(c, u)), u)), u));
        const v = add(a, scale(add(scale(b, 2), scale(c, 3 * u)), u));
        return { fraction: u, separation: magnitude(r), speed: magnitude(v) / dt,
            boundary: (u === 0 && atStart) || (u === 1 && atEnd) };
    });
}
