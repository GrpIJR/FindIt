
import os
import mysql.connector
from dotenv import load_dotenv

# Einstellungen aus der .env-Datei laden
load_dotenv()


def get_connection():
    """Stellt eine Verbindung zur MariaDB-Datenbank her."""

    connection = mysql.connector.connect(
        host=os.getenv("DB_HOST"),
        port=int(os.getenv("DB_PORT", 3306)),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        database=os.getenv("DB_NAME")
    )

    return connection


if __name__ == "__main__":
    try:
        connection = get_connection()

        print("Verbindung zur Datenbank erfolgreich!")

        connection.close()

    except mysql.connector.Error as error:
        print("Datenbankverbindung fehlgeschlagen:")
        print(error)