from flask import Blueprint, render_template, session, redirect, url_for, request, abort,flash,current_app
import bd
from datetime import date
from werkzeug.utils import secure_filename
import uuid
import os
from werkzeug.utils import secure_filename
import re

REGEX_INTERDIT = re.compile(r"[<>]")
EXTENSIONS_IMAGE = {"png", "jpg", "jpeg", "webp"}
bp_restauration = Blueprint("restauration", __name__)

EXTENSIONS_IMAGE = {"jpg", "jpeg", "png", "webp", "gif"}


CATEGORIES = [
    ("petit-dejeuner", "Petit-déjeuner", "🥐"),
    ("dejeuner", "Déjeuner", "🥗"),
    ("diner", "Dîner", "🍽️"),
]

QUANTITE_MAX = 20


def nombre_articles():
    return sum(session.get("panier", {}).values())


@bp_restauration.route("/", methods=["GET"])
def page_menu():
    with bd.creer_connexion() as conn:
        plats = bd.obtenir_plats(conn)

    plats_par_categorie = {cle: [] for cle, _, _ in CATEGORIES}
    for plat in plats:
        plats_par_categorie[plat["categorie"]].append(plat)

    return render_template(
        "restauration/menu.jinja",
        categories=CATEGORIES,
        plats_par_categorie=plats_par_categorie,
        nb_articles=nombre_articles()
    )


@bp_restauration.route("/panier", methods=["GET"])
def page_panier():
    panier = session.get("panier", {})
    lignes = []
    total = 0
    reservations = []

    if panier:
        ids_plats = []
        for cle in panier:
            ids_plats.append(int(cle))

        with bd.creer_connexion() as conn:
            plats = bd.obtenir_plats_par_ids(conn, ids_plats)

        for plat in plats:
            quantite = panier[str(plat["id"])]
            sous_total = plat["prix"] * quantite
            total += sous_total
            lignes.append({"plat": plat, "quantite": quantite, "sous_total": sous_total})

    id_utilisateur = session.get("id_utilisateur")
    if id_utilisateur:
        with bd.creer_connexion() as conn:
            reservations = bd.obtenir_reservations_utilisateur(conn, id_utilisateur)

    return render_template("restauration/panier.jinja", lignes=lignes, total=total, reservations=reservations)


@bp_restauration.route("/panier/ajouter/<int:id_plat>", methods=["POST"])
def ajouter_au_panier(id_plat):
    panier = session.get("panier", {})
    cle = str(id_plat)
    panier[cle] = min(panier.get(cle, 0) + 1, QUANTITE_MAX)
    session["panier"] = panier
    return redirect(url_for("restauration.page_menu"))


@bp_restauration.route("/panier/modifier/<int:id_plat>", methods=["POST"])
def modifier_panier(id_plat):
    panier = session.get("panier", {})
    cle = str(id_plat)

    if cle in panier:
        action = request.form.get("action")
        if action == "plus":
            panier[cle] = min(panier[cle] + 1, QUANTITE_MAX)
        elif action == "moins":
            panier[cle] -= 1
        elif action == "retirer":
            panier[cle] = 0

        if panier[cle] <= 0:
            del panier[cle]

    session["panier"] = panier
    return redirect(url_for("restauration.page_panier"))



@bp_restauration.route("/commander", methods=["POST"])
def commander():
    id_utilisateur = session.get("id_utilisateur")
    if not id_utilisateur:
        return redirect(url_for("compte.page_connexion"))

    if session.get("est_admin"):
        flash("Un administrateur ne peut pas commander.", "danger")
        return redirect(url_for("restauration.page_panier"))



    panier = session.get("panier", {})
    if not panier:
        return redirect(url_for("restauration.page_panier"))

    ids_plats = []
    for cle in panier:
        ids_plats.append(int(cle))

    with bd.creer_connexion() as conn:
        reservations = bd.obtenir_reservations_utilisateur(conn, id_utilisateur)

        if not reservations:
            flash("Vous devez avoir une réservation pour commander des repas.", "danger")
            return redirect(url_for("restauration.page_panier"))

        id_reservation = None
        if len(reservations) == 1:
            id_reservation = reservations[0]["id"]
        else:
            id_choisi = request.form.get("id_reservation", type=int)
            for reservation in reservations:
                if reservation["id"] == id_choisi:
                    id_reservation = id_choisi

        if id_reservation is None:
            flash("Choisissez la réservation pour cette commande.", "danger")
            return redirect(url_for("restauration.page_panier"))

        plats = bd.obtenir_plats_par_ids(conn, ids_plats)
        lignes = []
        for plat in plats:
            quantite = panier[str(plat["id"])]
            lignes.append((plat["id"], quantite, plat["prix"]))

        if not lignes:
            session.pop("panier", None)
            return redirect(url_for("restauration.page_panier"))

        id_commande = bd.creer_commande(conn, id_utilisateur, lignes, id_reservation)

    session.pop("panier", None)
    return redirect(url_for("restauration.page_confirmation", id_commande=id_commande))

@bp_restauration.route("/commande/<int:id_commande>", methods=["GET"])
def page_confirmation(id_commande):
    id_utilisateur = session.get("id_utilisateur")
    if not id_utilisateur:
        return redirect(url_for("compte.page_connexion"))

    with bd.creer_connexion() as conn:
        commande = bd.obtenir_commande(conn, id_commande, id_utilisateur)

    if not commande:
        abort(404)

    return render_template("restauration/confirmation.jinja", commande=commande)


def valider_carte(nom, numero, expiration, cvv):
    """Retourne un message d'erreur, ou None si tout est correct."""
    if not nom:
        return "Le nom sur la carte est obligatoire."
    if not (numero.isdigit() and len(numero) == 16):
        return "Le numéro de carte doit contenir 16 chiffres."
    try:
        mois, annee = expiration.split("/")
        mois, annee = int(mois), 2000 + int(annee)
    except ValueError:
        return "L'expiration doit être au format MM/AA."
    if not 1 <= mois <= 12:
        return "Le mois d'expiration est invalide."
    aujourdhui = date.today()
    if (annee, mois) < (aujourdhui.year, aujourdhui.month):
        return "Cette carte est expirée."
    if not (cvv.isdigit() and len(cvv) == 3):
        return "Le code CVV doit contenir 3 chiffres."
    return None


def enregistrer_image(fichier):
    """Enregistre l'image dans static/img. Retourne (nom_du_fichier, message_d_erreur)."""
    nom_original = fichier.filename
    extension = nom_original.rsplit(".", 1)[-1].lower() if "." in nom_original else ""
    if extension not in EXTENSIONS_IMAGE:
        return None, "L'image doit être au format jpg, jpeg, png, webp ou gif."

    nom_fichier = f"{uuid.uuid4().hex[:8]}_{secure_filename(nom_original)[-80:]}"
    fichier.save(os.path.join(current_app.root_path, "static", "img", nom_fichier))
    return nom_fichier, None

def admin_requis():
    """Refuse l'accès (403) si l'utilisateur n'est pas administrateur"""
    if not session.get("est_admin"):
        abort(403)


@bp_restauration.route("/admin", methods=["GET"])
def page_admin_menu():
    admin_requis()
    with bd.creer_connexion() as conn:
        plats = bd.obtenir_tous_les_plats(conn)

    plats_par_categorie = {cle: [] for cle, _, _ in CATEGORIES}
    for plat in plats:
        plats_par_categorie[plat["categorie"]].append(plat)

    return render_template("restauration/admin_menu.jinja",
                        categories=CATEGORIES,
                        plats_par_categorie=plats_par_categorie,
                        nom=session.pop("plat_nom", ""),
                        prix=session.pop("plat_prix", ""),
                        categorie=session.pop("plat_categorie", ""),
                        description=session.pop("plat_description", ""))


@bp_restauration.route("/admin/ajouter", methods=["POST"])



@bp_restauration.route("/admin/ajouter", methods=["POST"])
def ajouter_plat_menu():
    admin_requis()
    nom = request.form.get("nom", "").strip()
    description = request.form.get("description", "").strip()
    categorie = request.form.get("categorie", "")
    fichier_image = request.files.get("image")

    try:
        prix = round(float(request.form.get("prix", "").replace(",", ".")), 2)
    except ValueError:
        prix = 0

    if not nom or not description:
        flash("Le nom et la description sont obligatoires.", "danger")
    elif REGEX_INTERDIT.search(nom) or REGEX_INTERDIT.search(description):
        flash("Les caractères < et > sont interdits.", "danger")
    elif len(nom) > 100:
        flash("Le nom ne peut pas dépasser 100 caractères.", "danger")
    elif categorie not in [cle for cle, _, _ in CATEGORIES]:
        flash("Catégorie invalide.", "danger")
    elif not 0 < prix <= 500:
        flash("Le prix doit être entre 0,01 $ et 500 $.", "danger")
    elif not fichier_image or not fichier_image.filename:
        flash("L'image est obligatoire.", "danger")
    elif fichier_image.filename.rsplit(".", 1)[-1].lower() not in EXTENSIONS_IMAGE:
        flash("Format d'image non accepté (png, jpg, jpeg ou webp).", "danger")
    else:
        nom_image = f"{uuid.uuid4().hex[:8]}_{secure_filename(fichier_image.filename)}"
        os.makedirs(os.path.join("static", "img"), exist_ok=True)
        fichier_image.save(os.path.join("static", "img", nom_image))

        with bd.creer_connexion() as conn:
            bd.ajouter_plat(conn, nom, description, prix, categorie, nom_image)

        flash(f"« {nom} » a été ajouté au menu.", "success")
        return redirect(url_for("restauration.page_admin_menu"))

    session["plat_nom"] = nom
    session["plat_prix"] = request.form.get("prix", "")
    session["plat_categorie"] = categorie
    session["plat_description"] = description

    return redirect(url_for("restauration.page_admin_menu"))



@bp_restauration.route("/admin/basculer/<int:id_plat>", methods=["POST"])

def basculer_plat(id_plat):
    admin_requis()
    with bd.creer_connexion() as conn:
        bd.basculer_disponibilite_plat(conn, id_plat)
    return redirect(url_for("restauration.page_admin_menu"))

@bp_restauration.route("/admin/modifier/<int:id_plat>", methods=["GET"])


def page_modifier_plat(id_plat):
    admin_requis()
    with bd.creer_connexion() as conn:
        plat = bd.obtenir_plat(conn, id_plat)

    if not plat:
        abort(404)

    return render_template("restauration/admin_modifier_plat.jinja",
                           plat=plat, categories=CATEGORIES)



@bp_restauration.route("/admin/modifier/<int:id_plat>", methods=["POST"])
def modifier_plat_menu(id_plat):
    admin_requis()
    nom = request.form.get("nom", "").strip()
    description = request.form.get("description", "").strip()
    categorie = request.form.get("categorie", "")
    image = request.files.get("image")

    try:
        prix = round(float(request.form.get("prix", "").replace(",", ".")), 2)
    except ValueError:
        prix = 0

    erreur = None

    if not nom or not description:
        erreur = "Le nom et la description sont obligatoires."
    elif REGEX_INTERDIT.search(nom) or REGEX_INTERDIT.search(description):
        erreur = "Les caractères < et > sont interdits."
    elif len(nom) > 100:
        erreur = "Le nom ne peut pas dépasser 100 caractères."
    elif categorie not in [cle for cle, _, _ in CATEGORIES]:
        erreur = "Catégorie invalide."
    elif not 0 < prix <= 500:
        erreur = "Le prix doit être entre 0,01 $ et 500 $."

    nom_image = None

    if not erreur and image and image.filename:
        nom_image, erreur = enregistrer_image(image)

    if erreur:
        flash(erreur, "danger")
        return redirect(url_for("restauration.page_modifier_plat", id_plat=id_plat))

    with bd.creer_connexion() as conn:
        if not bd.obtenir_plat(conn, id_plat):
            abort(404)

        bd.modifier_plat(conn, id_plat, nom, description, prix, categorie, nom_image)

    flash(f"« {nom} » a été modifié.", "success")
    return redirect(url_for("restauration.page_admin_menu"))
