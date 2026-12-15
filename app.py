import os
import uuid
from datetime import datetime

from flask import (
    Flask,
    render_template,
    request,
    redirect,
    url_for,
    session,
    flash,
    abort
)

from werkzeug.security import generate_password_hash, check_password_hash
from mysql.connector.errors import IntegrityError

from database import get_connection


app = Flask(__name__)

# Geheimer Schlüssel aus der .env-Datei
app.secret_key = os.getenv("SECRET_KEY")

if not app.secret_key:
    raise RuntimeError("SECRET_KEY fehlt in der .env-Datei!")

# Einstellungen für Bild-Uploads
app.config["MAX_CONTENT_LENGTH"] = 25 * 1024 * 1024

UPLOAD_FOLDER = os.path.join(app.root_path, "static", "uploads")
ALLOWED_EXTENSIONS = {"jpg", "jpeg", "png", "webp"}

os.makedirs(UPLOAD_FOLDER, exist_ok=True)


# --------------------------------------------------
# HILFSFUNKTIONEN
# --------------------------------------------------

def load_categories():

    connection = None
    cursor = None

    try:
        connection = get_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute("""
            SELECT id, name
            FROM categories
            ORDER BY name ASC
        """)

        return cursor.fetchall()

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


def allowed_image(filename):

    if "." not in filename:
        return False

    extension = filename.rsplit(".", 1)[1].lower()

    return extension in ALLOWED_EXTENSIONS


# --------------------------------------------------
# GLOBALE NACHRICHTENANZEIGE
# --------------------------------------------------

@app.context_processor
def inject_unread_message_count():
    """
    Stellt die Anzahl ungelesener Nachrichten
    automatisch allen HTML-Templates zur Verfügung.
    """

    # Nicht angemeldete Benutzer haben keine Nachrichtenanzeige
    if "user_id" not in session:
        return {"unread_message_count": 0}

    connection = None
    cursor = None

    try:
        connection = get_connection()
        cursor = connection.cursor(dictionary=True)

        # Ungelesene Nachrichten des angemeldeten Benutzers zählen
        cursor.execute(
            """
            SELECT COUNT(*) AS anzahl
            FROM messages
            WHERE receiver_id = %s
              AND is_read = 0
            """,
            (session["user_id"],)
        )

        result = cursor.fetchone()

        return {
            "unread_message_count": result["anzahl"]
        }

    except Exception as error:

        # Ein Fehler beim Zählen soll nicht die ganze Seite blockieren
        print("Fehler beim Zählen ungelesener Nachrichten:", error)

        return {"unread_message_count": 0}

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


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
                ) AS beschreibung,

                (
                    SELECT item_images.image
                    FROM item_images
                    WHERE item_images.item_id = items.id
                    ORDER BY item_images.sort_order ASC,
                             item_images.id ASC
                    LIMIT 1
                ) AS bild

            FROM items

            LEFT JOIN locations
                ON items.location_id = locations.id

            ORDER BY items.created_at DESC
        """

        cursor.execute(sql)
        gegenstaende = cursor.fetchall()

        return render_template(
            "index.html",
            gegenstaende=gegenstaende,
            angemeldet=("user_id" in session),
            vorname=session.get("first_name"),
            nachname=session.get("last_name")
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
# ANZEIGE-DETAILS
# --------------------------------------------------

@app.route("/anzeige/<int:item_id>")
def item_details(item_id):

    connection = None
    cursor = None

    try:
        connection = get_connection()
        cursor = connection.cursor(dictionary=True)

        sql_item = """
            SELECT
                items.id,
                items.user_id AS ersteller_id,
                items.type,
                items.title,
                items.description,
                items.brand,
                items.status AS item_status,

                DATE_FORMAT(
                    items.date_occurred,
                    '%d.%m.%Y'
                ) AS datum,

                categories.name AS category_name,

                locations.name AS location_name,
                locations.street,
                locations.postal_code,
                locations.city,

                users.first_name AS ersteller

            FROM items

            INNER JOIN categories
                ON items.category_id = categories.id

            LEFT JOIN locations
                ON items.location_id = locations.id

            INNER JOIN users
                ON items.user_id = users.id

            WHERE items.id = %s
            LIMIT 1
        """

        cursor.execute(sql_item, (item_id,))
        item = cursor.fetchone()

        if not item:
            abort(404)

        sql_images = """
            SELECT image
            FROM item_images
            WHERE item_id = %s
            ORDER BY sort_order ASC, id ASC
        """

        cursor.execute(sql_images, (item_id,))
        bilder = cursor.fetchall()

        return render_template(
            "details.html",
            item=item,
            bilder=bilder,
            angemeldet=("user_id" in session),
            vorname=session.get("first_name"),
            eigener_beitrag=(
                "user_id" in session
                and session["user_id"] == item["ersteller_id"]
            )
        )

    except Exception as error:

        if getattr(error, "code", None) == 404:
            raise

        print("Fehler beim Laden der Anzeigendetails:", error)
        return "Fehler beim Laden der Anzeige.", 500

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


# --------------------------------------------------
# NACHRICHT ANZEIGENERSTELLER SENDEN
# --------------------------------------------------

@app.route("/anzeige/<int:item_id>/kontakt", methods=["POST"])
def send_message(item_id):

    if "user_id" not in session:
        flash("Bitte melde dich zuerst an.", "error")
        return redirect(url_for("login"))

    message = request.form.get("message", "").strip()

    if not message:
        flash("Bitte gib eine Nachricht ein.", "error")
        return redirect(url_for("item_details", item_id=item_id))

    if len(message) > 5000:
        flash(
            "Deine Nachricht darf maximal 5.000 Zeichen lang sein.",
            "error"
        )
        return redirect(url_for("item_details", item_id=item_id))

    connection = None
    cursor = None

    try:
        connection = get_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute(
            """
            SELECT user_id
            FROM items
            WHERE id = %s
            LIMIT 1
            """,
            (item_id,)
        )

        item = cursor.fetchone()

        if not item:
            abort(404)

        receiver_id = item["user_id"]
        sender_id = session["user_id"]

        if receiver_id == sender_id:
            flash(
                "Du kannst dir selbst keine Nachricht senden.",
                "error"
            )
            return redirect(url_for("item_details", item_id=item_id))

        cursor.execute(
            """
            INSERT INTO messages (
                sender_id,
                receiver_id,
                item_id,
                message,
                is_read
            )
            VALUES (%s, %s, %s, %s, 0)
            """,
            (sender_id, receiver_id, item_id, message)
        )

        connection.commit()

        flash(
            "Deine Nachricht wurde erfolgreich versendet!",
            "success"
        )

        return redirect(url_for("item_details", item_id=item_id))

    except Exception as error:

        if connection:
            connection.rollback()

        if getattr(error, "code", None) == 404:
            raise

        print("Fehler beim Versenden der Nachricht:", error)

        flash(
            "Die Nachricht konnte momentan nicht versendet werden.",
            "error"
        )

        return redirect(url_for("item_details", item_id=item_id))

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


# --------------------------------------------------
# POSTEINGANG
# --------------------------------------------------

@app.route("/nachrichten")
def inbox():

    if "user_id" not in session:
        flash("Bitte melde dich zuerst an.", "error")
        return redirect(url_for("login"))

    connection = None
    cursor = None

    try:
        connection = get_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute(
            """
            SELECT
                messages.id,
                messages.message,
                messages.is_read,
                messages.created_at,

                users.first_name AS kontakt_name,

                items.id AS item_id,
                items.title AS item_title

            FROM messages

            INNER JOIN users
                ON messages.sender_id = users.id

            LEFT JOIN items
                ON messages.item_id = items.id

            WHERE messages.receiver_id = %s

            ORDER BY messages.created_at DESC, messages.id DESC
            """,
            (session["user_id"],)
        )

        nachrichten = cursor.fetchall()

        return render_template(
            "messages.html",
            nachrichten=nachrichten,
            ordner="eingang",
            vorname=session.get("first_name")
        )

    except Exception as error:

        print("Fehler beim Laden des Posteingangs:", error)
        flash("Der Posteingang konnte nicht geladen werden.", "error")

        return redirect(url_for("index"))

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


# --------------------------------------------------
# POSTAUSGANG
# --------------------------------------------------

@app.route("/nachrichten/gesendet")
def sent_messages():

    if "user_id" not in session:
        flash("Bitte melde dich zuerst an.", "error")
        return redirect(url_for("login"))

    connection = None
    cursor = None

    try:
        connection = get_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute(
            """
            SELECT
                messages.id,
                messages.message,
                messages.is_read,
                messages.created_at,

                users.first_name AS kontakt_name,

                items.id AS item_id,
                items.title AS item_title

            FROM messages

            INNER JOIN users
                ON messages.receiver_id = users.id

            LEFT JOIN items
                ON messages.item_id = items.id

            WHERE messages.sender_id = %s

            ORDER BY messages.created_at DESC, messages.id DESC
            """,
            (session["user_id"],)
        )

        nachrichten = cursor.fetchall()

        return render_template(
            "messages.html",
            nachrichten=nachrichten,
            ordner="gesendet",
            vorname=session.get("first_name")
        )

    except Exception as error:

        print("Fehler beim Laden des Postausgangs:", error)
        flash("Der Postausgang konnte nicht geladen werden.", "error")

        return redirect(url_for("index"))

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


# --------------------------------------------------
# NACHRICHT ÖFFNEN
# --------------------------------------------------

@app.route("/nachricht/<int:message_id>")
def message_detail(message_id):

    if "user_id" not in session:
        flash("Bitte melde dich zuerst an.", "error")
        return redirect(url_for("login"))

    connection = None
    cursor = None

    try:
        connection = get_connection()
        cursor = connection.cursor(dictionary=True)

        # Nachricht laden. Zugriff nur für Absender oder Empfänger.
        cursor.execute(
            """
            SELECT
                messages.id,
                messages.sender_id,
                messages.receiver_id,
                messages.item_id,
                messages.message,
                messages.is_read,
                messages.created_at,
                messages.read_at,

                sender.first_name AS absender_name,
                receiver.first_name AS empfaenger_name,

                items.title AS item_title

            FROM messages

            INNER JOIN users AS sender
                ON messages.sender_id = sender.id

            INNER JOIN users AS receiver
                ON messages.receiver_id = receiver.id

            LEFT JOIN items
                ON messages.item_id = items.id

            WHERE messages.id = %s
              AND (
                    messages.sender_id = %s
                    OR messages.receiver_id = %s
              )

            LIMIT 1
            """,
            (
                message_id,
                session["user_id"],
                session["user_id"]
            )
        )

        nachricht = cursor.fetchone()

        if not nachricht:
            abort(404)

        # Nur beim Empfänger als gelesen markieren
        if (
            nachricht["receiver_id"] == session["user_id"]
            and not nachricht["is_read"]
        ):

            cursor.execute(
                """
                UPDATE messages
                SET
                    is_read = 1,
                    read_at = CURRENT_TIMESTAMP
                WHERE id = %s
                  AND receiver_id = %s
                  AND is_read = 0
                """,
                (message_id, session["user_id"])
            )

            connection.commit()

            nachricht["is_read"] = 1

        return render_template(
            "message_detail.html",
            nachricht=nachricht,
            eigener_name=session.get("first_name")
        )

    except Exception as error:

        if getattr(error, "code", None) == 404:
            raise

        print("Fehler beim Öffnen der Nachricht:", error)

        flash("Die Nachricht konnte nicht geöffnet werden.", "error")
        return redirect(url_for("inbox"))

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


# --------------------------------------------------
# AUF NACHRICHT ANTWORTEN
# --------------------------------------------------

@app.route("/nachricht/<int:message_id>/antworten", methods=["POST"])
def reply_message(message_id):

    if "user_id" not in session:
        flash("Bitte melde dich zuerst an.", "error")
        return redirect(url_for("login"))

    message = request.form.get("message", "").strip()

    if not message:
        flash("Bitte gib eine Antwort ein.", "error")
        return redirect(
            url_for("message_detail", message_id=message_id)
        )

    if len(message) > 5000:
        flash(
            "Deine Antwort darf maximal 5.000 Zeichen lang sein.",
            "error"
        )
        return redirect(
            url_for("message_detail", message_id=message_id)
        )

    connection = None
    cursor = None

    try:
        connection = get_connection()
        cursor = connection.cursor(dictionary=True)

        # Ursprüngliche Nachricht laden und Berechtigung prüfen
        cursor.execute(
            """
            SELECT
                sender_id,
                receiver_id,
                item_id
            FROM messages
            WHERE id = %s
              AND (
                    sender_id = %s
                    OR receiver_id = %s
              )
            LIMIT 1
            """,
            (
                message_id,
                session["user_id"],
                session["user_id"]
            )
        )

        original = cursor.fetchone()

        if not original:
            abort(404)

        # Antwort immer an den anderen Gesprächsteilnehmer
        if original["sender_id"] == session["user_id"]:
            receiver_id = original["receiver_id"]
        else:
            receiver_id = original["sender_id"]

        sender_id = session["user_id"]

        cursor.execute(
            """
            INSERT INTO messages (
                sender_id,
                receiver_id,
                item_id,
                message,
                is_read
            )
            VALUES (%s, %s, %s, %s, 0)
            """,
            (
                sender_id,
                receiver_id,
                original["item_id"],
                message
            )
        )

        new_message_id = cursor.lastrowid

        connection.commit()

        flash("Deine Antwort wurde erfolgreich versendet!", "success")

        return redirect(
            url_for("message_detail", message_id=new_message_id)
        )

    except Exception as error:

        if connection:
            connection.rollback()

        if getattr(error, "code", None) == 404:
            raise

        print("Fehler beim Antworten:", error)

        flash("Deine Antwort konnte nicht versendet werden.", "error")

        return redirect(
            url_for("message_detail", message_id=message_id)
        )

    finally:
        if cursor:
            cursor.close()

        if connection and connection.is_connected():
            connection.close()


# --------------------------------------------------
# ANZEIGE ERSTELLEN
# --------------------------------------------------

@app.route("/erstellen", methods=["GET", "POST"])
def create_item():

    if "user_id" not in session:
        flash("Bitte melde dich zuerst an.", "error")
        return redirect(url_for("login"))

    try:
        categories = load_categories()

    except Exception as error:
        print("Fehler beim Laden der Kategorien:", error)
        flash("Kategorien konnten nicht geladen werden.", "error")
        return redirect(url_for("index"))

    if request.method == "POST":

        item_type = request.form.get("type", "").strip()
        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()
        category_id = request.form.get("category_id", "").strip()
        brand = request.form.get("brand", "").strip()
        date_occurred = request.form.get("date_occurred", "").strip()

        location_name = request.form.get("location_name", "").strip()
        street = request.form.get("street", "").strip()
        postal_code = request.form.get("postal_code", "").strip()
        city = request.form.get("city", "").strip()

        images = [
            image for image in request.files.getlist("images")
            if image and image.filename
        ]

        if not all([
            item_type,
            title,
            category_id,
            date_occurred,
            location_name,
            city
        ]):
            flash("Bitte fülle alle Pflichtfelder aus.", "error")
            return render_template("create.html", categories=categories)

        if item_type not in ["verloren", "gefunden"]:
            flash("Bitte wähle einen gültigen Anzeigentyp.", "error")
            return render_template("create.html", categories=categories)

        if len(title) > 255:
            flash("Der Titel darf maximal 255 Zeichen lang sein.", "error")
            return render_template("create.html", categories=categories)

        if len(brand) > 100:
            flash("Die Marke darf maximal 100 Zeichen lang sein.", "error")
            return render_template("create.html", categories=categories)

        category_ids = [str(category["id"]) for category in categories]

        if category_id not in category_ids:
            flash("Bitte wähle eine gültige Kategorie.", "error")
            return render_template("create.html", categories=categories)

        try:
            datetime.strptime(date_occurred, "%Y-%m-%d")
        except ValueError:
            flash("Bitte gib ein gültiges Datum an.", "error")
            return render_template("create.html", categories=categories)

        if len(images) > 5:
            flash("Du kannst maximal 5 Bilder hochladen.", "error")
            return render_template("create.html", categories=categories)

        for image in images:
            if not allowed_image(image.filename):
                flash(
                    "Erlaubt sind nur JPG-, JPEG-, PNG- und WEBP-Bilder.",
                    "error"
                )
                return render_template("create.html", categories=categories)

        connection = None
        cursor = None
        saved_files = []

        try:
            connection = get_connection()
            cursor = connection.cursor()

            cursor.execute(
                """
                INSERT INTO locations (
                    name,
                    street,
                    postal_code,
                    city,
                    country
                )
                VALUES (%s, %s, %s, %s, %s)
                """,
                (
                    location_name,
                    street or None,
                    postal_code or None,
                    city,
                    "Deutschland"
                )
            )

            location_id = cursor.lastrowid

            cursor.execute(
                """
                INSERT INTO items (
                    user_id,
                    category_id,
                    type,
                    title,
                    description,
                    brand,
                    date_occurred,
                    location_id
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    session["user_id"],
                    int(category_id),
                    item_type,
                    title,
                    description or None,
                    brand or None,
                    date_occurred,
                    location_id
                )
            )

            item_id = cursor.lastrowid

            for position, image in enumerate(images):

                extension = image.filename.rsplit(".", 1)[1].lower()
                filename = f"{uuid.uuid4().hex}.{extension}"

                image_path = os.path.join(UPLOAD_FOLDER, filename)

                image.save(image_path)
                saved_files.append(image_path)

                cursor.execute(
                    """
                    INSERT INTO item_images (
                        item_id,
                        image,
                        sort_order
                    )
                    VALUES (%s, %s, %s)
                    """,
                    (item_id, filename, position)
                )

            connection.commit()

            flash("Deine Anzeige wurde erfolgreich erstellt!", "success")
            return redirect(url_for("item_details", item_id=item_id))

        except Exception as error:

            if connection:
                connection.rollback()

            for file_path in saved_files:
                if os.path.exists(file_path):
                    os.remove(file_path)

            print("Fehler beim Erstellen der Anzeige:", error)
            flash("Die Anzeige konnte nicht erstellt werden.", "error")

        finally:
            if cursor:
                cursor.close()

            if connection and connection.is_connected():
                connection.close()

    return render_template(
        "create.html",
        categories=categories
    )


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

        if not all([vorname, nachname, email, passwort]):
            flash("Bitte alle Pflichtfelder ausfüllen.", "error")
            return render_template("register.html")

        if len(passwort) < 8:
            flash("Das Passwort muss mindestens 8 Zeichen haben.", "error")
            return render_template("register.html")

        if "@" not in email or "." not in email.split("@")[-1]:
            flash("Bitte eine gültige E-Mail-Adresse eingeben.", "error")
            return render_template("register.html")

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

            session.clear()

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
# FEHLERBEHANDLUNG
# --------------------------------------------------

@app.errorhandler(413)
def file_too_large(error):

    flash(
        "Der Upload ist zu groß. Insgesamt sind maximal 25 MB erlaubt.",
        "error"
    )

    return redirect(url_for("create_item"))


# --------------------------------------------------
# ANWENDUNG STARTEN
# --------------------------------------------------

if __name__ == "__main__":
    app.run(debug=True)