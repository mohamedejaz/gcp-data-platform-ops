-- Drill 1: a "personal_email" column appears in the source with no classification.
ALTER TABLE `{{RAW}}.contact` ADD COLUMN IF NOT EXISTS personal_email STRING;
UPDATE `{{RAW}}.contact`
SET personal_email = CONCAT('private.', id, '@example.net')
WHERE MOD(CAST(SUBSTR(id, -3) AS INT64), 10) = 0;
