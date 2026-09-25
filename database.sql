-- ==========================================================
-- Dynamic QR Code Attendance System Database Schema
-- Maulana Azad National Institute of Technology (MANIT)
-- ==========================================================

CREATE DATABASE IF NOT EXISTS attendance_db;
USE attendance_db;

-- 1. Users Table (Professors and Students)
CREATE TABLE IF NOT EXISTS users (
    user_id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    email VARCHAR(100) UNIQUE NOT NULL,
    scholar_number VARCHAR(20) UNIQUE DEFAULT NULL,
    password VARCHAR(255) NOT NULL,
    role ENUM('professor', 'student') NOT NULL,
    roll_number VARCHAR(20) UNIQUE DEFAULT NULL, -- For students (e.g., 221112001)
    department VARCHAR(50) DEFAULT 'Computer Science & Engineering',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Migration for databases created before scholar-number login was added.
-- This block is safe to run repeatedly.
SET @has_scholar_number := (
    SELECT COUNT(*)
    FROM information_schema.columns
    WHERE table_schema = DATABASE()
      AND table_name = 'users'
      AND column_name = 'scholar_number'
);
SET @add_scholar_number_sql := IF(
    @has_scholar_number = 0,
    'ALTER TABLE users ADD COLUMN scholar_number VARCHAR(20) UNIQUE DEFAULT NULL AFTER email',
    'SELECT 1'
);
PREPARE add_scholar_number_stmt FROM @add_scholar_number_sql;
EXECUTE add_scholar_number_stmt;
DEALLOCATE PREPARE add_scholar_number_stmt;

-- 2. Subjects Table (Assigned to Professors)
CREATE TABLE IF NOT EXISTS subjects (
    subject_id INT AUTO_INCREMENT PRIMARY KEY,
    subject_code VARCHAR(20) UNIQUE NOT NULL,    -- e.g., CS-301
    subject_name VARCHAR(100) NOT NULL,           -- e.g., Computer Networks
    professor_id INT NOT NULL,
    semester INT DEFAULT 5,
    FOREIGN KEY (professor_id) REFERENCES users(user_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 3. Sessions Table (Active attendance windows with 1-minute TTL)
CREATE TABLE IF NOT EXISTS sessions (
    session_id INT AUTO_INCREMENT PRIMARY KEY,
    subject_id INT NOT NULL,
    session_code VARCHAR(20) NOT NULL,           -- Format: XY2601 (Initials + Year + Lecture)
    token VARCHAR(64) UNIQUE NOT NULL,           -- Cryptographic token (UUID / Hash)
    created_at DATETIME NOT NULL,
    expires_at DATETIME NOT NULL,                -- created_at + 1 minute
    status ENUM('active', 'expired', 'closed') DEFAULT 'active',
    FOREIGN KEY (subject_id) REFERENCES subjects(subject_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 4. Attendance Logs Table (Recorded scans)
CREATE TABLE IF NOT EXISTS attendance_logs (
    log_id INT AUTO_INCREMENT PRIMARY KEY,
    session_id INT NOT NULL,
    student_id INT NOT NULL,
    scanned_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    status ENUM('Present', 'Late', 'Invalid') DEFAULT 'Present',
    UNIQUE KEY unique_session_student (session_id, student_id), -- Prevents duplicate scans!
    FOREIGN KEY (session_id) REFERENCES sessions(session_id) ON DELETE CASCADE,
    FOREIGN KEY (student_id) REFERENCES users(user_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

