import { existsSync, mkdirSync } from 'node:fs';
import { resolve } from 'node:path';
import EmbeddedPostgres from 'embedded-postgres';

const directory = resolve('.local/postgres');
mkdirSync(resolve('.local'), { recursive: true });
const database = new EmbeddedPostgres({
  databaseDir: directory, user: 'courseshelf', password: 'courseshelf_local_only',
  port: Number(process.env.POSTGRES_PORT || 5432), persistent: true,
  authMethod: 'scram-sha-256', initdbFlags: ['--encoding=UTF8', '--locale=C'],
  postgresFlags: ['-c', 'listen_addresses=127.0.0.1'],
});
if (!existsSync(resolve(directory, 'PG_VERSION'))) await database.initialise();
await database.start();
const client = database.getPgClient();
await client.connect();
const result = await client.query("SELECT 1 FROM pg_database WHERE datname = 'courseshelf'");
if (!result.rowCount) await client.query('CREATE DATABASE courseshelf');
await client.end();
console.log('CourseShelf development PostgreSQL is ready on loopback. Press Ctrl+C to stop.');
let stopping = false;
async function stop() {
  if (stopping) return;
  stopping = true;
  await database.stop();
  process.exit(0);
}
process.on('SIGINT', stop);
process.on('SIGTERM', stop);
