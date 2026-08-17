from src.db.connection import get_connection

def screen_watchlist(sender: str, receiver: str, conn = None) -> dict:
    """
    Screens the sender and receiver against the watchlist.
    Matches are case-insensitive.
    Returns a dict with matches found, risk points, and whether to override to review.
    """
    should_close = False
    if conn is None:
        conn = get_connection()
        should_close = True
        
    cursor = conn.cursor()
    
    cursor.execute("SELECT entity_name, entity_type FROM watchlist WHERE is_active = 1")
    watchlist_entities = [dict(row) for row in cursor.fetchall()]
    
    if should_close:
        conn.close()
    
    sender_lower = sender.strip().lower()
    receiver_lower = receiver.strip().lower()
    
    matches = []
    
    for entity in watchlist_entities:
        entity_name_lower = entity["entity_name"].strip().lower()
        if sender_lower == entity_name_lower:
            matches.append({"entity": entity["entity_name"], "type": entity["entity_type"], "role": "sender"})
        if receiver_lower == entity_name_lower:
            matches.append({"entity": entity["entity_name"], "type": entity["entity_type"], "role": "receiver"})
            
    if matches:
        return {
            "matched": True,
            "points": 100,
            "force_review": True,
            "matches": matches
        }
        
    return {
        "matched": False,
        "points": 0,
        "force_review": False,
        "matches": []
    }
