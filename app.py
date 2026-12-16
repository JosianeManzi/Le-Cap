from flask import Flask,render_template
from dotenv import load_dotenv
import os
from routes_compte import bp_compte
from routes_chambres import bp_chambres
from routes_restauration import bp_restauration
from routes_reservations import bp_reservations



if not os.getenv("DB_USER"):
    load_dotenv(".env")

app = Flask(__name__)
app.jinja_env.autoescape = True
app.secret_key = os.getenv("SECRET_KEY")
app.register_blueprint(bp_compte, url_prefix="/compte")
app.register_blueprint(bp_chambres, url_prefix="/chambres")
app.register_blueprint(bp_restauration, url_prefix="/restauration")
app.register_blueprint(bp_reservations, url_prefix="/reservations")

@app.route("/")
def accueil():
    return render_template("index.jinja")

@app.route("/nous-joindre")
def nous_joindre():
    return render_template("nous_joindre.jinja")

ERREURS = {
    400: ("Requête invalide", "La demande envoyée n'a pas pu être comprise. Vérifiez les informations et réessayez."),
    401: ("Connexion requise", "Vous devez être connecté pour accéder à cette page."),
    403: ("Accès refusé", "Vous n'avez pas la permission d'accéder à cette page."),
    404: ("Page introuvable", "La page que vous cherchez n'existe pas ou a été déplacée."),
    405: ("Action non permise", "Cette page ne peut pas être ouverte de cette façon."),
    500: ("Erreur du serveur", "Un problème est survenu de notre côté. Veuillez réessayer plus tard."),
}

def page_erreur(erreur):
    titre, message = ERREURS[erreur.code]
    return render_template("erreur.jinja", code=erreur.code, titre=titre, message=message), erreur.code

for code_erreur in ERREURS:
    app.register_error_handler(code_erreur, page_erreur)

if __name__ == "__main__":
    app.run(debug=True)
