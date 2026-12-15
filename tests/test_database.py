
import os
import uuid

import mysql.connector
from dotenv import load_dotenv

load_dotenv()


def test_database():
    db = None
    cursor = None
    test_name = f"TEST_FINDIT_{uuid.uuid4().hex[:12]}"

    expected_tables = {
        "categories",
        "claims",
        "item_images",
        "items",
        "locations",
        "messages",
        "notifications",
        "reports",
        "users",
    }

    try:
        # Datenbankverbindung herstellen
        db = mysql.connector.connect(
            host=os.getenv("DB_HOST"),
            port=int(os.getenv("DB_PORT", 3306)),
            user=os.getenv("DB_USER"),
            password=os.getenv("DB_PASSWORD"),
            database=os.getenv("DB_NAME"),
        )

        cursor = db.cursor()

        # TEST 1: Verbindung pruefen
        cursor.execute("SELECT 1")
        assert cursor.fetchone()[0] == 1

        # TEST 2: Alle neun Tabellen pruefen
        cursor.execute("SHOW TABLES")
        tables = {table[0] for table in cursor.fetchall()}

        assert tables == expected_tables

        # TEST 3: Testdatensatz einfuegen
        cursor.execute(
            """
            INSERT INTO categories (name, description)
            VALUES (%s, %s)
            """,
            (
                test_name,
                "Automatischer FindIT-Datenbanktest",
            ),
        )
        db.commit()

        inserted_id = cursor.lastrowid

        # TEST 4: Datensatz auslesen
        cursor.execute(
            "SELECT id, name FROM categories WHERE id = %s",
            (inserted_id,),
        )

        result = cursor.fetchone()

        assert result is not None
        assert result[1] == test_name

        # TEST 5: Datensatz loeschen
        cursor.execute(
            "DELETE FROM categories WHERE id = %s",
            (inserted_id,),
        )
        db.commit()

        # TEST 6: Loeschung pruefen
        cursor.execute(
            "SELECT id FROM categories WHERE id = %s",
            (inserted_id,),
        )

        assert cursor.fetchone() is None

    finally:
        if cursor is not None:
            if db is not None and db.is_connected():
                db.rollback()
                cursor.execute(
                    "DELETE FROM categories WHERE name = %s",
                    (test_name,),
                )
                db.commit()

            cursor.close()

        if db is not None and db.is_connected():
            db.close()
