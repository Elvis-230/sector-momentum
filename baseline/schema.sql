CREATE DATABASE IF NOT EXISTS sector_momentum_db;
USE sector_momentum_db;
-- 1. Daily Adjusted Close Prices for Sector ETFs
CREATE TABLE IF NOT EXISTS sector_prices (
    ticker VARCHAR(10) NOT NULL,
    trade_date DATE NOT NULL,
    adj_close DECIMAL(10, 4) NOT NULL,
    PRIMARY KEY (ticker, trade_date)
) ENGINE=InnoDB;
-- 2. Rolling Factor Scores & Composite Rankings
CREATE TABLE IF NOT EXISTS factor_scores_history (
    calc_date DATE NOT NULL,
    ticker VARCHAR(10) NOT NULL,
    momentum_12_1 DECIMAL(8, 4),
    inv_volatility DECIMAL(8, 4),
    trend_200d DECIMAL(8, 4),
    composite_score DECIMAL(8, 4),
    is_qualified BOOLEAN,
    PRIMARY KEY (calc_date, ticker)
) ENGINE=InnoDB;
-- 3. Trade Execution & Portfolio Audit Log
CREATE TABLE IF NOT EXISTS trade_audit_log (
    execution_id INT AUTO_INCREMENT PRIMARY KEY,
    rebalance_date DATETIME NOT NULL,
    ticker VARCHAR(10) NOT NULL,
    target_weight DECIMAL(5, 4),
    target_shares DECIMAL(10, 2),
    execution_status VARCHAR(50),
    notes TEXT
) ENGINE=InnoDB;
