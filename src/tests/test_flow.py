import sys
import os
import json
import sqlite3

# Add project root to path
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from src.db.connection import init_db, get_connection
from src.services.decision import process_transaction

def run_tests():
    print("=== Starting Integration Tests ===")
    
    # 1. Reset database
    # Let's delete the database file if it exists, to run in a clean state
    db_file = "compliance_risk_engine.db"
    if os.path.exists(db_file):
        try:
            os.remove(db_file)
            print("Removed old database file for clean test run.")
        except Exception as e:
            print(f"Could not remove database file: {e}")
            
    init_db()
    
    # Check that tables exist and seeded data is correct
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) as count FROM rules")
    print(f"Rules seeded: {cursor.fetchone()['count']}")
    cursor.execute("SELECT COUNT(*) as count FROM country_risk")
    print(f"Countries seeded: {cursor.fetchone()['count']}")
    cursor.execute("SELECT COUNT(*) as count FROM watchlist")
    print(f"Watchlist items seeded: {cursor.fetchone()['count']}")
    conn.close()

    # ----------------------------------------------------
    # TEST 1: Normal Approved Transaction
    # ----------------------------------------------------
    print("\n--- Test 1: APPROVED transaction ---")
    tx1 = {
        "transaction_id": "TX_NORMAL_001",
        "sender": "Alice Smith",
        "receiver": "Bob Johnson",
        "amount": 150.00,
        "currency": "USD",
        "source_country": "US",
        "destination_country": "UK",
        "customer_id": "cust_alice"
    }
    res1 = process_transaction(tx1)
    print(f"Decision: {res1['decision']}")
    print(f"Risk Score: {res1['risk_score']}")
    print(f"Triggered Rules: {res1['triggered_rules']}")
    assert res1['decision'] == "APPROVED"
    assert res1['risk_score'] < 30
    assert len(res1['triggered_rules']) == 0

    # ----------------------------------------------------
    # TEST 2: High Amount Rule Triggered
    # ----------------------------------------------------
    print("\n--- Test 2: HIGH_AMOUNT (> 10000) transaction ---")
    tx2 = {
        "transaction_id": "TX_HIGH_002",
        "sender": "Alice Smith",
        "receiver": "Bob Johnson",
        "amount": 15000.00,
        "currency": "USD",
        "source_country": "US",
        "destination_country": "UK",
        "customer_id": "cust_alice"
    }
    res2 = process_transaction(tx2)
    print(f"Decision: {res2['decision']}")
    print(f"Risk Score: {res2['risk_score']}")
    print(f"Triggered Rules: {res2['triggered_rules']}")
    print(f"Alerts Created: {res2['alerts_created']}")
    print(f"Case ID: {res2['case_id']}")
    
    # HIGH_AMOUNT: 30 pts. UK country risk: 10 pts. Total = 40 pts.
    # Score 40 is MEDIUM risk -> decision REVIEW
    assert res2['decision'] == "REVIEW"
    assert "HIGH_AMOUNT" in res2['triggered_rules']
    assert res2['case_id'] is not None
    assert "HIGH_AMOUNT" in res2['alerts_created']

    # ----------------------------------------------------
    # TEST 3: High Risk Country Check
    # ----------------------------------------------------
    print("\n--- Test 3: HIGH_RISK_COUNTRY (US -> XX) transaction ---")
    tx3 = {
        "transaction_id": "TX_GEO_003",
        "sender": "Alice Smith",
        "receiver": "Bob Johnson",
        "amount": 100.00,
        "currency": "USD",
        "source_country": "US",
        "destination_country": "XX", # XX risk is 70
        "customer_id": "cust_alice"
    }
    res3 = process_transaction(tx3)
    print(f"Decision: {res3['decision']}")
    print(f"Risk Score: {res3['risk_score']}")
    print(f"Triggered Rules: {res3['triggered_rules']}")
    print(f"Alerts Created: {res3['alerts_created']}")
    print(f"Case ID: {res3['case_id']}")
    
    # XX country score: 70 pts. HIGH_RISK_COUNTRY rule: 40 pts. Total = 110 pts.
    # Score 110 >= 70 -> decision BLOCKED
    assert res3['decision'] == "BLOCKED"
    assert "HIGH_RISK_COUNTRY" in res3['triggered_rules']
    assert res3['case_id'] is not None

    # ----------------------------------------------------
    # TEST 4: Watchlist Screening Match
    # ----------------------------------------------------
    print("\n--- Test 4: WATCHLIST match (sender: John Doe) transaction ---")
    tx4 = {
        "transaction_id": "TX_WATCHLIST_004",
        "sender": "John Doe", # Watchlist entity (case-insensitive check)
        "receiver": "Bob Johnson",
        "amount": 100.00,
        "currency": "USD",
        "source_country": "US",
        "destination_country": "UK", # UK is 10
        "customer_id": "cust_john"
    }
    res4 = process_transaction(tx4)
    print(f"Decision: {res4['decision']}")
    print(f"Risk Score: {res4['risk_score']}")
    print(f"Triggered Rules: {res4['triggered_rules']}")
    print(f"Alerts Created: {res4['alerts_created']}")
    print(f"Case ID: {res4['case_id']}")
    
    # Watchlist: 100 pts. Country risk UK: 10 pts. Total = 110 pts.
    # Score 110 >= 70 -> decision BLOCKED (and case/alert created)
    assert res4['decision'] == "BLOCKED"
    assert "WATCHLIST_MATCH" in res4['alerts_created']
    assert res4['case_id'] is not None

    # ----------------------------------------------------
    # TEST 5: Velocity Analysis
    # ----------------------------------------------------
    print("\n--- Test 5: VELOCITY check (RAPID_TRANSFERS) ---")
    # Let's insert 5 fast transactions first
    print("Submitting 5 rapid transactions for customer 'cust_velocity'...")
    for i in range(5):
        tx_temp = {
            "transaction_id": f"TX_VEL_{i}",
            "sender": "Velocity Sender",
            "receiver": "Bob Johnson",
            "amount": 50.00,
            "currency": "USD",
            "source_country": "US",
            "destination_country": "UK",
            "customer_id": "cust_velocity"
        }
        res_temp = process_transaction(tx_temp)
        assert res_temp['decision'] == "APPROVED"
        
    # The 6th transaction should trigger RAPID_TRANSFERS
    print("Submitting 6th transaction for customer 'cust_velocity'...")
    tx_velocity_breach = {
        "transaction_id": "TX_VEL_BREACH",
        "sender": "Velocity Sender",
        "receiver": "Bob Johnson",
        "amount": 50.00,
        "currency": "USD",
        "source_country": "US",
        "destination_country": "UK",
        "customer_id": "cust_velocity"
    }
    res_vel = process_transaction(tx_velocity_breach)
    print(f"Decision: {res_vel['decision']}")
    print(f"Risk Score: {res_vel['risk_score']}")
    print(f"Triggered Rules: {res_vel['triggered_rules']}")
    
    # RAPID_TRANSFERS rule: 25 pts. Country UK: 10 pts. Total = 35 pts.
    # Score 35 is MEDIUM -> decision REVIEW
    assert "RAPID_TRANSFERS" in res_vel['triggered_rules']
    assert res_vel['decision'] == "REVIEW"

    # ----------------------------------------------------
    # TEST 6: New Customer Large Amount
    # ----------------------------------------------------
    print("\n--- Test 6: NEW_CUSTOMER_LARGE ---")
    tx_new_large = {
        "transaction_id": "TX_NEW_LARGE_006",
        "sender": "New Sender",
        "receiver": "Bob Johnson",
        "amount": 6000.00, # > 5000
        "currency": "USD",
        "source_country": "US",
        "destination_country": "UK", # 10 pts
        "customer_id": "cust_new" # first transaction ever
    }
    res_new = process_transaction(tx_new_large)
    print(f"Decision: {res_new['decision']}")
    print(f"Risk Score: {res_new['risk_score']}")
    print(f"Triggered Rules: {res_new['triggered_rules']}")
    
    # NEW_CUSTOMER_LARGE: 20 pts. Country UK: 10 pts. Total = 30 pts.
    # Score 30 is MEDIUM -> decision REVIEW
    assert "NEW_CUSTOMER_LARGE" in res_new['triggered_rules']
    assert res_new['decision'] == "REVIEW"

    # ----------------------------------------------------
    # TEST 7: Idempotency Check
    # ----------------------------------------------------
    print("\n--- Test 7: Idempotency ---")
    print("Resubmitting transaction TX_NORMAL_001...")
    res_idem = process_transaction(tx1)
    print(f"Reused Existing: {res_idem.get('reused_existing')}")
    assert res_idem.get('reused_existing') is True
    assert res_idem['decision'] == "APPROVED"

    # ----------------------------------------------------
    # TEST 8: Audit Logs Check
    # ----------------------------------------------------
    print("\n--- Test 8: Verify Audit Logs ---")
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT event_type, metadata FROM audit_logs WHERE transaction_id = 'TX_HIGH_002' ORDER BY id ASC")
    events = cursor.fetchall()
    print(f"Events logged for TX_HIGH_002:")
    for ev in events:
        print(f" - {ev['event_type']}: {ev['metadata'][:80]}...")
    conn.close()
    
    assert len(events) >= 5 # received, watchlist, geo, velocity, rules, risk, decision, case, etc.

    print("\n=== All Tests Passed Successfully! ===")

if __name__ == "__main__":
    run_tests()
