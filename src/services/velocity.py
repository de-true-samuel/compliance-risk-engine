from src.db.connection import get_connection

def check_velocity(customer_id: str, current_tx_id: str, conn = None) -> dict:
    """
    Checks transaction velocity signals for a given customer.
    Looks back 10 minutes, 1 hour, and 24 hours.
    Returns a dict with velocity counts and totals.
    """
    should_close = False
    if conn is None:
        conn = get_connection()
        should_close = True
        
    cursor = conn.cursor()
    
    # 1. Transactions in last 10 minutes (excluding current)
    cursor.execute("""
        SELECT COUNT(*) as cnt FROM transactions 
        WHERE customer_id = ? AND transaction_id != ? 
        AND created_at >= strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-10 minutes')
    """, (customer_id, current_tx_id))
    tx_10m = cursor.fetchone()["cnt"]
    
    # 2. Transactions in last 1 hour
    cursor.execute("""
        SELECT COUNT(*) as cnt FROM transactions 
        WHERE customer_id = ? AND transaction_id != ? 
        AND created_at >= strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-1 hour')
    """, (customer_id, current_tx_id))
    tx_1h = cursor.fetchone()["cnt"]
    
    # 3. Transactions in last 24 hours
    cursor.execute("""
        SELECT COUNT(*) as cnt, COALESCE(SUM(amount), 0) as total_amt FROM transactions 
        WHERE customer_id = ? AND transaction_id != ? 
        AND created_at >= strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-24 hours')
    """, (customer_id, current_tx_id))
    row_24h = cursor.fetchone()
    tx_24h = row_24h["cnt"]
    amt_24h = row_24h["total_amt"]
    
    # 4. Check if the customer is "new" (account age / first transaction)
    # We can check the age of the first transaction for this customer
    cursor.execute("""
        SELECT MIN(created_at) as first_tx FROM transactions 
        WHERE customer_id = ? AND transaction_id != ?
    """, (customer_id, current_tx_id))
    first_tx_time = cursor.fetchone()["first_tx"]
    
    # If no prior transaction, or if first transaction was within the last 24 hours
    is_new = False
    if first_tx_time is None:
        is_new = True
    else:
        # Check if first transaction was within last 24 hours
        cursor.execute("""
            SELECT 1 WHERE ? >= strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '-24 hours')
        """, (first_tx_time,))
        if cursor.fetchone():
            is_new = True
            
    if should_close:
        conn.close()
    
    return {
        "tx_10m": tx_10m,
        "tx_1h": tx_1h,
        "tx_24h": tx_24h,
        "amount_24h": float(amt_24h),
        "is_new_customer": is_new
    }
