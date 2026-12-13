-- Drill 3: pretend the pipeline stopped 3 days ago.
UPDATE `{{RAW}}.account`
SET _fivetran_synced = TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 3 DAY)
WHERE TRUE;
