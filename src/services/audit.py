import json
from src.db.connection import get_connection

def log_audit_event(transaction_id: str, event_type: str, metadata: dict = None, conn = None) -> None:
    """
    Inserts a record into the audit_logs table.
    Ensures that metadata is serialized to a JSON string.
    If an active connection is passed, it will be reused.
    """
    metadata_json = json.dumps(metadata) if metadata else None
    
    should_close = False
    if conn is None:
        conn = get_connection()
        should_close = True
        
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO audit_logs (transaction_id, event_type, metadata)
        VALUES (?, ?, ?)
    """, (transaction_id, event_type, metadata_json))
    
    if should_close:
        conn.commit()
        conn.close()
