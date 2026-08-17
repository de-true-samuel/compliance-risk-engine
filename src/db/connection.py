import sqlite3
import os
import json
from dotenv import load_dotenv

load_dotenv()

DB_FILE = os.getenv("DB_FILE", "compliance_risk_engine.db")

def get_connection():
    """Returns a connection to the SQLite database."""
    conn = sqlite3.connect(DB_FILE)
    # Enable foreign keys
    conn.execute("PRAGMA foreign_keys = ON;")
    # Return row objects for dict-like access
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    """Initializes the database schema and seeds initial data."""
    conn = get_connection()
    cursor = conn.cursor()

    # 1. Create Tables
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS transactions (
        id TEXT PRIMARY KEY,
        transaction_id TEXT UNIQUE NOT NULL,
        sender TEXT NOT NULL,
        receiver TEXT NOT NULL,
        amount REAL NOT NULL,
        currency TEXT DEFAULT 'USD',
        country_from TEXT NOT NULL,
        country_to TEXT NOT NULL,
        customer_id TEXT NOT NULL,
        created_at TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
    );
    """)

    # Index on customer_id and created_at for high performance velocity checks
    cursor.execute("""
    CREATE INDEX IF NOT EXISTS idx_transactions_customer_created 
    ON transactions(customer_id, created_at);
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS rules (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT UNIQUE NOT NULL,
        risk_points INTEGER NOT NULL,
        description TEXT,
        is_active INTEGER DEFAULT 1
    );
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS risk_assessments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        transaction_id TEXT NOT NULL,
        score INTEGER NOT NULL,
        decision TEXT NOT NULL,
        risk_category TEXT NOT NULL,
        triggered_rules TEXT NOT NULL, -- JSON list of rules
        created_at TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
        FOREIGN KEY(transaction_id) REFERENCES transactions(transaction_id)
    );
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS alerts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        transaction_id TEXT NOT NULL,
        alert_type TEXT NOT NULL,
        status TEXT DEFAULT 'OPEN',
        created_at TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
        FOREIGN KEY(transaction_id) REFERENCES transactions(transaction_id)
    );
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS cases (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        alert_id INTEGER,
        transaction_id TEXT,
        status TEXT DEFAULT 'OPEN', -- OPEN, UNDER_REVIEW, RESOLVED, ESCALATED
        assigned_to TEXT DEFAULT NULL,
        opened_at TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
        closed_at TEXT DEFAULT NULL,
        notes TEXT,
        FOREIGN KEY(alert_id) REFERENCES alerts(id),
        FOREIGN KEY(transaction_id) REFERENCES transactions(transaction_id)
    );
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS audit_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        transaction_id TEXT NOT NULL,
        event_type TEXT NOT NULL,
        timestamp TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
        metadata TEXT -- JSON string
    );
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS country_risk (
        country_code TEXT PRIMARY KEY,
        risk_score INTEGER NOT NULL
    );
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS watchlist (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        entity_name TEXT UNIQUE NOT NULL,
        entity_type TEXT DEFAULT 'INDIVIDUAL',
        is_active INTEGER DEFAULT 1
    );
    """)

    # 2. Seed Seed Data
    # Seed Rules
    initial_rules = [
        ("HIGH_AMOUNT", 30, "Transaction amount is greater than 10,000 USD", 1),
        ("RAPID_TRANSFERS", 25, "More than 5 transfers from the same sender within 10 minutes", 1),
        ("HIGH_RISK_COUNTRY", 40, "Destination country is listed as a high-risk country", 1),
        ("NEW_CUSTOMER_LARGE", 20, "New customer attempting large transfer (> 5,000 USD)", 1)
    ]
    cursor.executemany("""
    INSERT OR IGNORE INTO rules (name, risk_points, description, is_active)
    VALUES (?, ?, ?, ?)
    """, initial_rules)

    # Seed Country Risk
    initial_countries = [
        ("US", 10),
        ("UK", 10),
        ("NG", 25),
        ("XX", 70)
    ]
    cursor.executemany("""
    INSERT OR IGNORE INTO country_risk (country_code, risk_score)
    VALUES (?, ?)
    """, initial_countries)

    # Seed Watchlist
    initial_watchlist = [
        ("John Doe", "INDIVIDUAL", 1),
        ("Risky Corp", "CORPORATION", 1),
        ("Example Entity", "INDIVIDUAL", 1)
    ]
    cursor.executemany("""
    INSERT OR IGNORE INTO watchlist (entity_name, entity_type, is_active)
    VALUES (?, ?, ?)
    """, initial_watchlist)

    conn.commit()
    conn.close()
    print("Database initialized successfully.")

if __name__ == "__main__":
    init_db()
