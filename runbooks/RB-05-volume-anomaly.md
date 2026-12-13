# RB-05 Volume anomaly / duplicates

**Detect:** monitor `volume` (row count jump/drop/emptied), dbt `unique` test failure, Dataplex `id-unique` rule failing.

## Triage
1. How big? `SELECT * FROM platform_ops.table_volume WHERE table_name = '<t>' ORDER BY snapshot_ts DESC LIMIT 10`
2. Duplicates? `SELECT id, COUNT(*) c FROM <raw>.<t> GROUP BY id HAVING c > 1 LIMIT 20`
3. Real business change or bad load? A marketing import can legitimately add 10k leads; a +100% jump with duplicated ids is a bad load.
4. Table emptied? Check Fivetran for a re-sync in progress, and audit logs for a `TRUNCATE`/`DELETE`/table replace.

## Fix
- Duplicates in a Fivetran table: Fivetran merges on primary key, so true duplicates mean something outside Fivetran wrote to it (audit log!) -> remove those writes, then re-sync the table from Fivetran (Connector > Schema > table > Re-sync).
- Emptied table: BigQuery **time travel** (7 days): `CREATE TABLE <raw>.<t>_restore AS SELECT * FROM <raw>.<t> FOR SYSTEM_TIME AS OF TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 2 HOUR)` then compare and swap. (Re-apply policy tags afterwards: `setup_policy_tags.py`.)
- Then `dbt build --target prod`.

## Verify
- dbt tests and Dataplex scan green; next monitor run quiet.
