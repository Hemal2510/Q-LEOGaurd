import type { ForecastReply, ForecastRequest } from './ConjunctionForecastWorker';

type Identity = Pick<ForecastRequest, 'revision' | 'snapshotId'>;

export class ForecastJob {
    private revision = 0;
    private sequence = 0;
    private active?: Identity;

    public invalidate(): void {
        this.revision++;
        this.active = undefined;
    }

    public start(): Identity {
        const id = { revision: this.revision, snapshotId: ++this.sequence };
        this.active = id;
        return id;
    }

    public accept(reply: ForecastReply): boolean {
        if (!this.active || reply.revision !== this.active.revision || reply.snapshotId !== this.active.snapshotId) return false;
        if (reply.kind !== 'progress') this.active = undefined;
        return true;
    }
}
