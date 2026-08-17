from src.db.connection import get_connection

def get_country_risk_score(country_code: str, conn = None) -> int:
    """
    Looks up the risk score for a country code in the database.
    If the country code is not found, defaults to 0.
    """
    should_close = False
    if conn is None:
        conn = get_connection()
        should_close = True
        
    cursor = conn.cursor()
    
    cursor.execute(
        "SELECT risk_score FROM country_risk WHERE country_code = ?",
        (country_code.strip().upper(),)
    )
    row = cursor.fetchone()
    
    if should_close:
        conn.close()
    
    if row:
        return row["risk_score"]
    
    return 0
