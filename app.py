
from flask import Flask, render_template
from database import get_connection

app = Flask(__name__)


@app.route("/")
def index():

    connection = None
    cursor = None

    try:
        # Verbindung zur lokalen MariaDB herstellen
        connection = get_connection()
        cursor = connection.cursor(dictionary=True)

        # Gegenstände aus der Datenbank laden
        sql = """
            SELECT
                items.id,
                items.title AS titel,

                COALESCE(
                    NULLIF(locations.name, ''),
                    NULLIF(
                        CONCAT_WS(
                            ', ',
                            NULLIF(locations.postal_code, ''),
                            NULLIF(locations.city, '')
                        ),
                        ''
                    ),
                    'Kein Ort angegeben'
                ) AS ort,

                COALESCE(
                    DATE_FORMAT(items.date_occurred, '%d.%m.%Y'),
                    'Kein Datum'
                ) AS datum,

                CASE
                    WHEN items.type = 'gefunden' THEN 'Gefunden'
                    WHEN items.type = 'verloren' THEN 'Vermisst'
                    ELSE 'Unbekannt'
                END AS status,

                COALESCE(items.description, '') AS beschreibung

            FROM items

            LEFT JOIN locations
                ON items.location_id = locations.id

            ORDER BY items.created_at DESC
        """

        cursor.execute(sql)
        gegenstaende = cursor.fetchall()

        # Daten an die HTML-Seite übergeben
        return render_template(
            "index.html",
            gegenstaende=gegenstaende
        )

    except Exception as error:
        print("Fehler beim Laden der Gegenstände:", error)

        return (
            "Fehler beim Laden der Datenbank. "
            "Bitte Konsole überprüfen.",
            500
        )

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


if __name__ == "__main__":
    app.run(debug=True)
