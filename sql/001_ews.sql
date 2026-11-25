-- Early-warning research tables (schema ews) in the shared dev database. Idempotent: safe to re-run.
--   ews.bank_quarter  one row per bank-quarter 2005Q1-2022Q4: score, tier, drivers, ratios, what-if inputs ($M)
--   ews.flag          red-flag indicators breached (Elevated+ banks and every bank that later failed)
--   ews.kpi           indicator catalog: threshold, basis, CAMELS component, remediation, sources
--   ews.metric        backtest results of the score (walk-forward)
--   ews.passage       guidance library for the analyst agent (full-text indexed)
-- Names: failed banks only; all other banks are pseudonyms (docs/SCOPE.md). No certificate numbers for them.
IF SCHEMA_ID('ews') IS NULL EXEC('CREATE SCHEMA ews');
GO
IF OBJECT_ID('ews.bank_quarter') IS NULL
CREATE TABLE ews.bank_quarter (
    bq nvarchar(30) NOT NULL CONSTRAINT pk_ews_bq PRIMARY KEY,
    bank_key nvarchar(20) NOT NULL, bank nvarchar(120) NOT NULL, quarter nchar(7) NOT NULL, report_date date NOT NULL,
    state nvarchar(2) NULL, outcome nvarchar(40) NOT NULL, failed_within_1y float NULL,
    risk_score float NULL, tier nvarchar(10) NULL, lens nvarchar(12) NULL, rank_in_quarter int NULL,
    credit_pct float NULL, rate_pct float NULL,
    driver_1 nvarchar(40) NULL, driver_2 nvarchar(40) NULL, driver_3 nvarchar(40) NULL,
    red_flags int NULL, top_red_flag nvarchar(120) NULL, tier_action nvarchar(200) NULL,
    equity_ratio float NULL, leverage_ratio float NULL, npl_ratio float NULL, texas_ratio float NULL, roa float NULL,
    cre_to_capital float NULL, construction_to_capital float NULL, brokered_share float NULL, uninsured_share float NULL,
    unrealized_loss_equity float NULL, htm_adjusted_equity float NULL, uninsured_coverage float NULL, loan_growth_1y float NULL,
    assets_m float NULL, equity_m float NULL, tier1_m float NULL, deposits_m float NULL, uninsured_m float NULL,
    cash_m float NULL, afs_fv_m float NULL, htm_fv_m float NULL, htm_cost_m float NULL, afs_cost_m float NULL,
    loans_m float NULL, noncurrent_m float NULL, reserves_m float NULL, loss_to_critical_m float NULL,
    loss_to_undercap_m float NULL
);
GO
IF COL_LENGTH('ews.bank_quarter', 'outside_loss_range') IS NULL
    ALTER TABLE ews.bank_quarter ADD outside_loss_range int NULL;   -- 1 = larger than any failure the loss model had seen
GO
-- added 2026-11-24: calibrated failure probability, predicted loss rate if failed, expected cost to the DIF
IF COL_LENGTH('ews.bank_quarter', 'pd_1y') IS NULL
    ALTER TABLE ews.bank_quarter ADD pd_1y float NULL, loss_rate_pred float NULL, rank_expected_loss int NULL,
                                     expected_loss_m float NULL;
GO
-- added 2026-11-25: loan book by type for the bank-detail page and remediation_plan ($ millions; nco = annualized)
IF COL_LENGTH('ews.bank_quarter', 'nc_cons_m') IS NULL
    ALTER TABLE ews.bank_quarter ADD loans_cons_m float NULL, nc_cons_m float NULL, nco_cons_m float NULL, loans_cre_m float NULL, nc_cre_m float NULL, nco_cre_m float NULL, loans_mf_m float NULL, nc_mf_m float NULL, nco_mf_m float NULL, loans_res_m float NULL, nc_res_m float NULL, nco_res_m float NULL, loans_ci_m float NULL, nc_ci_m float NULL, nco_ci_m float NULL, loans_con_m float NULL, nc_con_m float NULL, nco_con_m float NULL;
GO
IF COL_LENGTH('ews.flag', 'value') IS NULL
    ALTER TABLE ews.flag ADD value float NULL;   -- the bank's value of the indicator's metric (vs kpi.threshold)
GO
IF COL_LENGTH('ews.flag', 'threshold') IS NULL
    ALTER TABLE ews.flag ADD threshold float NULL;   -- threshold in force on the report date (PCA rules changed in 2015)
GO
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'ix_ews_bq_quarter')
    CREATE INDEX ix_ews_bq_quarter ON ews.bank_quarter (quarter, rank_in_quarter) INCLUDE (bank, risk_score, tier);
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'ix_ews_bq_bank')
    CREATE INDEX ix_ews_bq_bank ON ews.bank_quarter (bank_key, report_date);
GO
IF OBJECT_ID('ews.flag') IS NULL
CREATE TABLE ews.flag (bq nvarchar(30) NOT NULL, flag_id nvarchar(30) NOT NULL, severity int NOT NULL,
                       CONSTRAINT pk_ews_flag PRIMARY KEY (bq, flag_id));
IF OBJECT_ID('ews.kpi') IS NULL
CREATE TABLE ews.kpi (
    id nvarchar(30) NOT NULL CONSTRAINT pk_ews_kpi PRIMARY KEY, label nvarchar(120) NOT NULL, camels nchar(1) NOT NULL,
    metric nvarchar(40) NOT NULL, op nvarchar(2) NOT NULL, threshold float NOT NULL, severity int NOT NULL,
    basis nvarchar(30) NOT NULL, supervisor nvarchar(400) NOT NULL, bank nvarchar(300) NOT NULL,
    source_titles nvarchar(800) NOT NULL, source_urls nvarchar(1000) NOT NULL);
IF OBJECT_ID('ews.metric') IS NULL
CREATE TABLE ews.metric (period nvarchar(30) NOT NULL, score nvarchar(20) NOT NULL, roc_auc float, pr_auc float,
                         recall_critical_top1pct float, recall_high_top5pct float, positives int,
                         CONSTRAINT pk_ews_metric PRIMARY KEY (period, score));
IF OBJECT_ID('ews.calibration') IS NULL
CREATE TABLE ews.calibration (period nvarchar(30) NOT NULL CONSTRAINT pk_ews_calibration PRIMARY KEY,
                              expected_failure_rows float, observed_failure_rows int, brier float, brier_base_rate float,
                              expected_cost_bn float, actual_cost_bn float);
IF OBJECT_ID('ews.passage') IS NULL
CREATE TABLE ews.passage (passage_id int IDENTITY CONSTRAINT pk_ews_passage PRIMARY KEY,
                          source_key nvarchar(20) NOT NULL, title nvarchar(200) NOT NULL, url nvarchar(400) NOT NULL,
                          page int NOT NULL, text nvarchar(max) NOT NULL);
GO
IF NOT EXISTS (SELECT 1 FROM sys.fulltext_catalogs WHERE name = 'kb_ft') CREATE FULLTEXT CATALOG kb_ft;
GO
IF NOT EXISTS (SELECT 1 FROM sys.fulltext_indexes WHERE object_id = OBJECT_ID('ews.passage'))
    CREATE FULLTEXT INDEX ON ews.passage (text LANGUAGE 1033, title LANGUAGE 1033)
        KEY INDEX pk_ews_passage ON kb_ft WITH CHANGE_TRACKING AUTO;
GO
-- One row per pipeline step run (Data Factory -> Container Apps job, pipeline/run_step.py)
IF OBJECT_ID('ews.pipeline_log') IS NULL
CREATE TABLE ews.pipeline_log (log_id int IDENTITY CONSTRAINT pk_ews_pipeline_log PRIMARY KEY,
                               run_id nvarchar(64) NOT NULL, step nvarchar(20) NOT NULL, status nvarchar(20) NOT NULL,
                               seconds float NULL, checks_json nvarchar(4000) NULL, error nvarchar(2000) NULL,
                               logged_at datetime2 NOT NULL CONSTRAINT df_ews_pipeline_log DEFAULT SYSUTCDATETIME());
GO
-- One row per quarter: what the dashboard's header cards show.
CREATE OR ALTER VIEW ews.v_quarter AS
SELECT quarter, report_date, COUNT(*) AS banks,
       SUM(CASE WHEN tier = 'Critical' THEN 1 ELSE 0 END) AS critical,
       SUM(CASE WHEN tier = 'High' THEN 1 ELSE 0 END) AS high,
       SUM(CASE WHEN tier = 'Elevated' THEN 1 ELSE 0 END) AS elevated,
       SUM(CASE WHEN failed_within_1y = 1 THEN 1 ELSE 0 END) AS failed_within_1y,
       SUM(CASE WHEN tier = 'Critical' AND failed_within_1y = 1 THEN 1 ELSE 0 END) AS critical_failed_within_1y,
       SUM(assets_m) AS assets_m, SUM(pd_1y) AS expected_failures, SUM(expected_loss_m) AS expected_dif_loss_m
FROM ews.bank_quarter GROUP BY quarter, report_date;
GO
