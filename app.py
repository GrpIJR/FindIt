
import os

from flask import (
    Flask,
    render_template,
    request,
    redirect,
    url_for,
    session,
    flash
)

from werkzeug.security import generate_password_hash, check_password_hash
from mysql.connector.errors import IntegrityError

from database import get_connection


app = Flask(__name__)

# Geheimer Schlüssel aus der .env-Datei
app.secret_key = os.getenv("SECRET_KEY")

if not app.secret_key:
    raise RuntimeError("SECRET_KEY fehlt in der .env-Datei!")


# --------------------------------------------------
# STARTSEITE
# --------------------------------------------------

@app.route("/")
def index():

    connection = None
    cursor = None

    try:
        connection = get_connection()
        cursor = connection.cursor(dictionary=True)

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

                DATE_FORMAT(
                    items.date_occurred,
                    '%d.%m.%Y'
                ) AS datum,

                CASE
                    WHEN items.type = 'gefunden'
                    THEN 'Gefunden'
                    WHEN items.type = 'verloren'
                    THEN 'Vermisst'
                    ELSE 'Unbekannt'
                END AS status,

                COALESCE(
                    items.description,
                    ''
                ) AS beschreibung

            FROM items

            LEFT JOIN locations
                ON items.location_id = locations.id

            ORDER BY items.created_at DESC
        """

        cursor.execute(sql)
        gegenstaende = cursor.fetchall()

        return render_template(
            "index.html",
            gegenstaende=gegenstaende
        )

    except Exception as error:
        print("Fehler beim Laden der Gegenstände:", error)

        return "Fehler beim Laden der Datenbank.", 500

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


# --------------------------------------------------
# REGISTRIERUNG
# --------------------------------------------------

@app.route("/register", methods=["GET", "POST"])
def register():

    if request.method == "POST":

        vorname = request.form.get("first_name", "").strip()
        nachname = request.form.get("last_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        passwort = request.form.get("password", "")

        telefon = request.form.get("phone", "").strip()
        strasse = request.form.get("street", "").strip()
        plz = request.form.get("postal_code", "").strip()
        stadt = request.form.get("city", "").strip()

        # Pflichtfelder überprüfen
        if not all([vorname, nachname, email, passwort]):
            flash("Bitte alle Pflichtfelder ausfüllen.", "error")
            return render_template("register.html")

        if len(passwort) < 8:
            flash("Das Passwort muss mindestens 8 Zeichen haben.", "error")
            return render_template("register.html")

        if "@" not in email or "." not in email.split("@")[-1]:
            flash("Bitte eine gültige E-Mail-Adresse eingeben.", "error")
            return render_template("register.html")

        # Passwort sicher hashen
        passwort_hash = generate_password_hash(passwort)

        connection = None
        cursor = None

        try:
            connection = get_connection()
            cursor = connection.cursor()

            sql = """
                INSERT INTO users (
                    first_name,
                    last_name,
                    email,
                    password,
                    phone,
                    street,
                    postal_code,
                    city
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """

            cursor.execute(
                sql,
                (
                    vorname,
                    nachname,
                    email,
                    passwort_hash,
                    telefon or None,
                    strasse or None,
                    plz or None,
                    stadt or None
                )
            )

            connection.commit()

            flash(
                "Registrierung erfolgreich! Du kannst dich jetzt anmelden.",
                "success"
            )

            return redirect(url_for("login"))

        except IntegrityError:
            if connection:
                connection.rollback()

            flash("Diese E-Mail-Adresse ist bereits registriert.", "error")

        except Exception as error:
            if connection:
                connection.rollback()

            print("Registrierungsfehler:", error)
            flash("Registrierung fehlgeschlagen.", "error")

        finally:
            if cursor:
                cursor.close()

            if connection and connection.is_connected():
                connection.close()

    return render_template("register.html")


# --------------------------------------------------
# LOGIN
# --------------------------------------------------

@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        email = request.form.get("email", "").strip().lower()
        passwort = request.form.get("password", "")

        connection = None
        cursor = None

        try:
            connection = get_connection()
            cursor = connection.cursor(dictionary=True)

            sql = """
                SELECT
                    id,
                    first_name,
                    last_name,
                    email,
                    password,
                    role,
                    status
                FROM users
                WHERE email = %s
                LIMIT 1
            """

            cursor.execute(sql, (email,))
            user = cursor.fetchone()

            if not user or not check_password_hash(
                user["password"], passwort
            ):
                flash("E-Mail oder Passwort ist falsch.", "error")
                return render_template("login.html")

            if user["status"] != "active":
                flash("Dein Konto ist momentan nicht aktiv.", "error")
                return render_template("login.html")

            # Alte Session-Daten entfernen
            session.clear()

            # Benutzer in der Session speichern
            session["user_id"] = user["id"]
            session["first_name"] = user["first_name"]
            session["last_name"] = user["last_name"]
            session["role"] = user["role"]

            flash("Du bist erfolgreich angemeldet!", "success")

            return redirect(url_for("index"))

        except Exception as error:
            print("Login-Fehler:", error)
            flash("Anmeldung momentan nicht möglich.", "error")

        finally:
            if cursor:
                cursor.close()

            if connection and connection.is_connected():
                connection.close()

    return render_template("login.html")


# --------------------------------------------------
# LOGOUT
# --------------------------------------------------

@app.route("/logout")
def logout():

    session.clear()

    flash("Du wurdest erfolgreich abgemeldet.", "success")

    return redirect(url_for("index"))


# --------------------------------------------------
# ANWENDUNG STARTEN
# --------------------------------------------------

if __name__ == "__main__":
    app.run(debug=True)
