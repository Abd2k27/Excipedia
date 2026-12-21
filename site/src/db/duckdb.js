import * as duckdb from '@duckdb/duckdb-wasm'

import duckdbWasm from '@duckdb/duckdb-wasm/dist/duckdb-mvp.wasm?url'
import mvpWorker from '@duckdb/duckdb-wasm/dist/duckdb-browser-mvp.worker.js?url'

import duckdbWasmEh from '@duckdb/duckdb-wasm/dist/duckdb-eh.wasm?url'
import ehWorker from '@duckdb/duckdb-wasm/dist/duckdb-browser-eh.worker.js?url'

const MANUAL_BUNDLES = {
  mvp: {
    mainModule: duckdbWasm,
    mainWorker: mvpWorker,
  },
  eh: {
    mainModule: duckdbWasmEh,
    mainWorker: ehWorker,
  },
}

export async function initDuckDB() {
  const bundle = await duckdb.selectBundle(MANUAL_BUNDLES)

  const worker = new Worker(bundle.mainWorker)
  const logger = new duckdb.ConsoleLogger()

  const db = new duckdb.AsyncDuckDB(logger, worker)

  await db.instantiate(bundle.mainModule, bundle.pthreadWorker)

  const conn = await db.connect()

  return { db, conn }
}
