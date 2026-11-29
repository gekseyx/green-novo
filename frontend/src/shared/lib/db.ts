import Dexie, { type Table } from "dexie";

/**
 * Локальное хранилище платформы (IndexedDB, офлайн-режим). Каркас:
 * команды расширяют схему под свои модули — кэш списков, черновики записей
 * и т.п. Миграции схемы — через this.version(N).stores({...}).
 */
export interface CacheEntry {
  /** Ключ кэша, например "plants:list" */
  key: string;
  value: unknown;
  updatedAt: number;
}

class GreenNovoDB extends Dexie {
  cache!: Table<CacheEntry, string>;

  constructor() {
    super("green_novo");
    this.version(1).stores({
      cache: "key, updatedAt",
    });
  }
}

export const db = new GreenNovoDB();
