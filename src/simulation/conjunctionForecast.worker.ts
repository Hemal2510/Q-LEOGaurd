import { runConjunctionForecast, type ForecastReply, type ForecastRequest } from './ConjunctionForecastWorker';

self.onmessage = ({ data }: MessageEvent<ForecastRequest>) => {
    const { revision, snapshotId } = data;
    const send = (message: ForecastReply) => self.postMessage(message);
    try {
        const result = runConjunctionForecast(data, (fraction) => send({ kind: 'progress', revision, snapshotId, fraction }));
        send({ kind: 'complete', revision, snapshotId, result });
    } catch (error) {
        send({ kind: 'failed', revision, snapshotId, message: error instanceof Error ? error.message : String(error) });
    }
};
