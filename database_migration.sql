-- Finance Manager Database Migration
-- Run this script against your expense_db database

-- Create groups table
CREATE TABLE IF NOT EXISTS groups (
    group_id INT AUTO_INCREMENT PRIMARY KEY,
    group_name VARCHAR(255) NOT NULL,
    group_code VARCHAR(20) NOT NULL UNIQUE,
    created_by INT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (created_by) REFERENCES users(user_id) ON DELETE CASCADE,
    INDEX idx_group_code (group_code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Create group_members table
CREATE TABLE IF NOT EXISTS group_members (
    group_member_id INT AUTO_INCREMENT PRIMARY KEY,
    group_id INT NOT NULL,
    user_id INT NOT NULL,
    role ENUM('admin', 'member') DEFAULT 'member',
    joined_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (group_id) REFERENCES groups(group_id) ON DELETE CASCADE,
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE,
    UNIQUE KEY unique_membership (group_id, user_id),
    INDEX idx_user (user_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Add group_id to expenses table
ALTER TABLE expenses ADD COLUMN IF NOT EXISTS group_id INT DEFAULT NULL;
ALTER TABLE expenses ADD INDEX IF NOT EXISTS idx_expenses_group (group_id);

-- Add group_id to income table
ALTER TABLE income ADD COLUMN IF NOT EXISTS group_id INT DEFAULT NULL;
ALTER TABLE income ADD INDEX IF NOT EXISTS idx_income_group (group_id);

-- Update settings table
ALTER TABLE settings ADD COLUMN IF NOT EXISTS biometric_enabled TINYINT(1) DEFAULT 0;
ALTER TABLE settings ADD COLUMN IF NOT EXISTS nfc_enabled TINYINT(1) DEFAULT 0;

-- Create spending_patterns table for analysis caching
CREATE TABLE IF NOT EXISTS spending_patterns (
    pattern_id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    pattern_type VARCHAR(50) NOT NULL,
    pattern_value VARCHAR(255) NOT NULL,
    frequency INT DEFAULT 0,
    average_amount DECIMAL(10, 2) DEFAULT 0,
    last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE,
    UNIQUE KEY unique_pattern (user_id, pattern_type, pattern_value),
    INDEX idx_user_pattern (user_id, pattern_type)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Create notification_history table
CREATE TABLE IF NOT EXISTS notification_history (
    notification_id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    notification_type VARCHAR(100) NOT NULL,
    title VARCHAR(255) NOT NULL,
    message TEXT NOT NULL,
    priority VARCHAR(20) DEFAULT 'medium',
    is_read TINYINT(1) DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE,
    INDEX idx_user_unread (user_id, is_read),
    INDEX idx_created_at (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Ensure proper indexing on key tables
ALTER TABLE expenses ADD INDEX IF NOT EXISTS idx_user_date (user_id, date);
ALTER TABLE income ADD INDEX IF NOT EXISTS idx_user_date (user_id, date);
ALTER TABLE expenses ADD INDEX IF NOT EXISTS idx_user_category (user_id, category);

-- Create view for quick group statistics
CREATE OR REPLACE VIEW v_group_statistics AS
SELECT 
    g.group_id,
    g.group_name,
    COUNT(DISTINCT gm.user_id) as member_count,
    COUNT(DISTINCT e.expense_id) as total_expenses,
    COUNT(DISTINCT i.income_id) as total_income,
    SUM(COALESCE(e.amount, 0)) as total_expense_amount,
    SUM(COALESCE(i.amount, 0)) as total_income_amount
FROM groups g
LEFT JOIN group_members gm ON g.group_id = gm.group_id
LEFT JOIN expenses e ON g.group_id = e.group_id
LEFT JOIN income i ON g.group_id = i.group_id
GROUP BY g.group_id, g.group_name;

