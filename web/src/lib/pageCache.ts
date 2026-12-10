const memory = new Map<string, unknown>();

export function readCache<T>(key: string): T | null {
  return (memory.get(key) as T | undefined) ?? null;
}

export function writeCache<T>(key: string, value: T): void {
  memory.set(key, value);
}
