export interface ConjunctionEvent {
    id: string;
    satelliteAId: string;
    satelliteBId: string;
    tcaTimestamp: number;
    missDistanceMeters: number;
    relativeVelocityMps: number;
    riskScore: number;
    boundary: boolean;
    pc?: number;
    pcProvenance?: string;
}
