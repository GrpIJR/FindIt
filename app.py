
from flask import Flask, render_template

app = Flask(__name__)

@app.route("/")
def index():
    beispiele = [
        {
            "titel": "Schlüsselbund mit blauem Anhänger",
            "ort": "Hamburg-Billstedt",
            "datum": "07.12.2026",
            "status": "Gefunden",
            "beschreibung": "Ein Schlüsselbund mit mehreren Schlüsseln und einem blauen Anhänger."
        },
        {
            "titel": "Schwarzer Rucksack",
            "ort": "Hamburg-Mitte",
            "datum": "06.12.2026",
            "status": "Vermisst",
            "beschreibung": "Schwarzer Rucksack, vermutlich in der Bahn liegen gelassen."
        },
        {
            "titel": "Silberne Trinkflasche",
            "ort": "Hamburg-Wandsbek",
            "datum": "05.12.2026",
            "status": "Gefunden",
            "beschreibung": "Silberne Edelstahl-Trinkflasche."
        }
    ]

    return render_template("index.html", gegenstaende=beispiele)


if __name__ == "__main__":
    app.run(debug=True)
