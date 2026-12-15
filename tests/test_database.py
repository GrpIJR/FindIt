
import os
import mysql.connector
from dotenv import load_dotenv

load_dotenv()


def test_database():
    try:
        db = mysql.connector.connect(
            host=os.getenv("DB_HOST"),
            port=int(os.getenv("DB_PORT", 3306)),
            user=os.getenv("DB_USER"),
            password=os.getenv("DB_PASSWORD"),
            database=os.getenv("DB_NAME")
        )

        print("VERBINDUNG ERFOLGREICH!")

        cursor = db.cursor()

        # TEST 1: SELECT
        print("\n--- TEST 1: SELECT ---")
        cursor.execute("SELECT 1")
        print("Ergebnis:", cursor.fetchone())

        # TEST 2: Tabellen anzeigen
        print("\n--- TEST 2: TABELLEN ---")
        cursor.execute("SHOW TABLES")
        tables = cursor.fetchall()

        for table in tables:
            print("Tabelle:", table[0])

        # TEST 3: Tabellenstruktur anzeigen
        print("\n--- TEST 3: TABELLENSTRUKTUR ---")

        for table in tables:
            table_name = table[0]

            cursor.execute(f"DESCRIBE `{table_name}`")

            print(f"\nTabelle: {table_name}")

            for column in cursor.fetchall():
                print(column[0], "-", column[1])


        # TEST 4: INSERT
        print("\n--- TEST 4: INSERT ---")

        test_name = "TESTKATEGORIE_FIINDIT"

        cursor.execute(
            "INSERT INTO categories (name, description) VALUES (%s, %s)",
            (test_name, "Testeintrag zur Prüfung der Datenbankverbindung")
        )

        db.commit()

        inserted_id = cursor.lastrowid

        print("Datensatz gespeichert!")
        print("Neue ID:", inserted_id)

        # TEST 5: SELECT
        print("\n--- TEST 5: SELECT ---")

        cursor.execute(
            "SELECT id, name, description FROM categories WHERE id = %s",
            (inserted_id,)
        )

        result = cursor.fetchone()

        print("Ausgelesener Datensatz:", result)

        # TEST 6: TESTDATENSATZ LÖSCHEN
        print("\n--- TEST 6: AUFRÄUMEN ---")

        cursor.execute(
            "DELETE FROM categories WHERE id = %s",
            (inserted_id,)
        )

        db.commit()

        print("Testdatensatz wieder gelöscht!")

        cursor.close()
        db.close()

        print("\nAlle Datenbanktests abgeschlossen!")

    except mysql.connector.Error as err:
        print("DATENBANKFEHLER:", err)

    except Exception as err:
        print("FEHLER:", err)


if __name__ == "__main__":
    test_database()
