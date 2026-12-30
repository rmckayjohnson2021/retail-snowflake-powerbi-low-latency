-- PREPARED DIAGNOSTICS ONLY: not executed as part of the offline simulation.
-- Replace both UTC timestamp placeholders with a reviewed, bounded incident
-- window. Use the existing dedicated warehouse and an approved monitoring role.
-- Do not grant ACCOUNTADMIN to a reporting user. No warehouse mutation here.
-- These SELECTs can consume compute when explicitly executed. Keep output private:
-- query IDs are correlation keys, not public evidence. No query text is selected.

-- A. Recent completed queries, including client-generated statements.
-- The function window is based on END TIME; allow a small margin around the
-- recorded action. A 10,000-row cap can truncate busy windows: narrow the window
-- or collect additional bounded slices. Role visibility also limits results.
-- This function does not expose Account Usage's pruning/cache/spill columns.
SELECT QUERY_ID, START_TIME, END_TIME, WAREHOUSE_SIZE,
       QUERY_TYPE, EXECUTION_STATUS, ERROR_CODE,
       TOTAL_ELAPSED_TIME, EXECUTION_TIME, COMPILATION_TIME,
       QUEUED_PROVISIONING_TIME, QUEUED_OVERLOAD_TIME, QUEUED_REPAIR_TIME,
       TRANSACTION_BLOCKED_TIME, BYTES_SCANNED, ROWS_PRODUCED
FROM TABLE(RETAIL_ANALYTICS_LAB.INFORMATION_SCHEMA.QUERY_HISTORY_BY_WAREHOUSE(
    WAREHOUSE_NAME => 'RETAIL_LAB_WH',
    END_TIME_RANGE_START => TO_TIMESTAMP_TZ('{{INCIDENT_START_UTC}}'),
    END_TIME_RANGE_END => TO_TIMESTAMP_TZ('{{INCIDENT_END_UTC}}'),
    RESULT_LIMIT => 10000,
    INCLUDE_CLIENT_GENERATED_STATEMENT => TRUE
))
ORDER BY START_TIME, QUERY_ID;

-- B. Enriched historical metrics. Account Usage can lag up to 45 minutes and
-- requires appropriate existing visibility. The START TIME window differs from
-- A's END TIME window: choose boundaries broad enough to include the same query
-- IDs. Do not conclude 'no source query' from a delayed or unauthorized view.
-- PROFILE query IDs privately before attributing pruning or spill causes.
SELECT QUERY_ID, START_TIME, END_TIME, WAREHOUSE_SIZE,
       EXECUTION_STATUS, ERROR_CODE,
       TOTAL_ELAPSED_TIME, EXECUTION_TIME, COMPILATION_TIME,
       QUEUED_PROVISIONING_TIME, QUEUED_OVERLOAD_TIME, QUEUED_REPAIR_TIME,
       TRANSACTION_BLOCKED_TIME, BYTES_SCANNED,
       PARTITIONS_SCANNED, PARTITIONS_TOTAL,
       100.0 * PARTITIONS_SCANNED / NULLIF(PARTITIONS_TOTAL, 0) AS PARTITIONS_SCANNED_PCT,
       100.0 * PERCENTAGE_SCANNED_FROM_CACHE AS LOCAL_DATA_CACHE_PCT,
       BYTES_SPILLED_TO_LOCAL_STORAGE, BYTES_SPILLED_TO_REMOTE_STORAGE,
       BYTES_WRITTEN_TO_RESULT, ROWS_WRITTEN_TO_RESULT
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE WAREHOUSE_NAME = 'RETAIL_LAB_WH'
  AND START_TIME >= TO_TIMESTAMP_TZ('{{INCIDENT_START_UTC}}')
  AND START_TIME < TO_TIMESTAMP_TZ('{{INCIDENT_END_UTC}}')
ORDER BY START_TIME, QUERY_ID;
