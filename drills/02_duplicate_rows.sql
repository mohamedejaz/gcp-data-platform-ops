-- Drill 2: a bad load inserts every opportunity twice.
INSERT INTO `{{RAW}}.opportunity`
SELECT * FROM `{{RAW}}.opportunity`;
