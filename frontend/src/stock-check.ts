import type {StockResult} from './api';

export const STOCK_FRESH_MS = 30_000;
export const READ_TIMEOUT_MS = 10_000;

export type StockCheck =
  | {key: string; status: 'ready'; result: StockResult; checkedAt: number}
  | {key: string; status: 'error'; message: string}
  | {key: string; status: 'expired'};

export function stockCheckKey(query: string, generation: number, refresh: number, quantity: string): string {
  return JSON.stringify([query, generation, refresh, quantity]);
}

export function currentStockCheck(check: StockCheck | undefined, key: string, active: boolean): StockCheck | undefined {
  return active && check?.key === key ? check : undefined;
}

export function remainingStockFreshness(checkedAt: number, now: number): number {
  return Math.max(0, STOCK_FRESH_MS - Math.max(0, now - checkedAt));
}

export async function readWithDeadline<T>(read: (signal: AbortSignal) => Promise<T>, signal: AbortSignal, timeoutMs = READ_TIMEOUT_MS): Promise<T> {
  const controller = new AbortController();
  const cancel = () => controller.abort(signal.reason);
  let timedOut = false;
  signal.addEventListener('abort', cancel, {once: true});
  if (signal.aborted) cancel();
  const timer = setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, timeoutMs);
  try {
    controller.signal.throwIfAborted();
    const result = await read(controller.signal);
    controller.signal.throwIfAborted();
    return result;
  } catch (error) {
    if (signal.aborted) throw signal.reason;
    if (timedOut) throw new Error('Business server did not respond. Try Refresh.');
    if (error instanceof TypeError) throw new Error('Could not reach the business server. Try Refresh.');
    throw error;
  } finally {
    clearTimeout(timer);
    signal.removeEventListener('abort', cancel);
  }
}
