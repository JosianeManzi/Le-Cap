import os
from flask import Blueprint, render_template, request, jsonify, session, redirect, url_for, flash,abort
import bd
import hashlib

bp_compte = Blueprint("compte", __name__)


def hacher_mdp(mdp):
    """hacher mdp"""
    return hashlib.sha512(mdp.encode('utf-8')).hexdigest()


@bp_compte.route("/creer", methods=["GET"])
def page_creer_compte():
    return render_template("comptes/creer_compte.jinja")


@bp_compte.route("/creer_admin", methods=["GET"])
def page_creer_compte_admin():
    return render_template("comptes/creer_compte_admin.jinja")


@bp_compte.route("/connexion", methods=["GET"])
def page_connexion():
    return render_template("comptes/connexion.jinja")


@bp_compte.route("/verifier_courriel", methods=["POST"])
def verifier_courriel():
    courriel = request.form.get("courriel", "").strip()
    with bd.creer_connexion() as conn:
        existe = bd.utilisateur_existe(conn, courriel)
    return jsonify({"existe": existe})


@bp_compte.route("/creer_compte", methods=["POST"])
def creer_compte():
    courriel = request.form.get("courriel", "").strip()
    mot_de_passe = request.form.get("mot_de_passe", "").strip()
    nom = request.form.get("nom", "").strip()
    prenom = request.form.get("prenom", "").strip()
    mot_de_passe_hache = hacher_mdp(mot_de_passe)

    try:
        with bd.creer_connexion() as conn:
            bd.ajouter_utilisateur(conn, courriel, mot_de_passe_hache, nom, prenom)
            utilisateur = bd.chercher_utilisateur(conn, courriel, mot_de_passe_hache)

    except Exception as e:
        return jsonify({"succes": False, "message": "Erreur serveur."}), 500

    session["id_utilisateur"] = utilisateur["id"]
    session["nom"] = utilisateur["nom"]

    return jsonify({"succes": True, "message": "Compte créé avec succès."}), 201


@bp_compte.route("/connexion", methods=["POST"])
def connexion():

    courriel = request.form.get("courriel", "").strip()
    mot_de_passe = request.form.get("mot_de_passe", "").strip()

    if not courriel or not mot_de_passe:
        flash("Le courriel et le mot de passe sont obligatoires.")
        return redirect(url_for("compte.page_connexion"))

    mot_de_passe_hache = hacher_mdp(mot_de_passe)

    try:
        with bd.creer_connexion() as conn:
            utilisateur = bd.chercher_utilisateur(conn, courriel, mot_de_passe_hache)
    except Exception:
        flash("Erreur serveur, veuillez réessayer.")
        return redirect(url_for("compte.page_connexion"))

    if not utilisateur:
        flash("Courriel ou mot de passe invalide.")
        return redirect(url_for("compte.page_connexion"))

    session["id_utilisateur"] = utilisateur["id"]
    session["nom"] = utilisateur["nom"]
    session["est_admin"] = bool(utilisateur["est_admin"])

    chambre = session.pop("apres_connexion", None)
    if chambre and not session["est_admin"]:
        return redirect(chambre)
    return redirect(url_for("compte.page_utilisateur"))


@bp_compte.route('/deconnexion')
def deconnexion():
    nom = session.get('nom')
    session.clear()
    return redirect(url_for('compte.page_connexion'))

@bp_compte.route("/creer_admin", methods=["POST"])
def creer_compte_admin():
    courriel = request.form.get("courriel", "").strip()
    mot_de_passe = request.form.get("mot_de_passe", "").strip()
    nom = request.form.get("nom", "").strip()
    prenom = request.form.get("prenom", "").strip()
    code_secret = request.form.get("code_secret", "").strip()

    if code_secret != os.getenv("CODE_SECRET_ADMIN"):
        return jsonify({"succes": False, "message": "Code secret invalide."}), 403

    mot_de_passe_hache = hacher_mdp(mot_de_passe)

    try:
        with bd.creer_connexion() as conn:
            bd.ajouter_utilisateur(conn, courriel, mot_de_passe_hache, nom, prenom, est_admin=1)
            utilisateur = bd.chercher_utilisateur(conn, courriel, mot_de_passe_hache)
    except Exception as e:
        print("ERREUR CREER_COMPTE_ADMIN:", e)

        return jsonify({"succes": False, "message": "Erreur serveur."}), 500

    session["id_utilisateur"] = utilisateur["id"]
    session["nom"] = utilisateur["nom"]
    session["est_admin"] = bool(utilisateur["est_admin"])

    return jsonify({"succes": True, "message": "Compte admin créé avec succès."}), 201


@bp_compte.route("/clients", methods=["GET"])
def page_clients():
    if not session.get("est_admin"):
        abort(403)
    with bd.creer_connexion() as conn:
        clients = bd.obtenir_clients(conn)
    return render_template("admin/clients.jinja", clients=clients)


@bp_compte.route("/clients/<int:id_client>", methods=["GET"])
def page_detail_client(id_client):
    if not session.get("est_admin"):
        abort(403)
    with bd.creer_connexion() as conn:
        client = bd.obtenir_client(conn, id_client)
        if not client:
            abort(404)
        sejours = bd.obtenir_sejours_client(conn, id_client)
        commandes = bd.obtenir_commandes_client(conn, id_client)
    return render_template("admin/client_detail.jinja", client=client, sejours=sejours, commandes=commandes)


@bp_compte.route("/comptes/utilisateur")


def page_utilisateur():
    id_utilisateur = session.get("id_utilisateur")
    if not id_utilisateur:
        return redirect(url_for("compte.page_connexion"))

    with bd.creer_connexion() as conn:
        bd.supprimer_reservations_passees(conn)
        utilisateur = bd.obtenir_utilisateur(conn, id_utilisateur)
        reservations = bd.obtenir_reservations_utilisateur(conn, id_utilisateur)
        repas = bd.obtenir_repas_utilisateur(conn, id_utilisateur)

    if session.get("est_admin"):
        return render_template("admin/tableau_bord.jinja", utilisateur=utilisateur)

    for reservation in reservations:
        reservation["repas"] = []
        reservation["total_repas"] = 0

    total_repas = 0
    for plat in repas:
        plat["total"] = plat["prix_unitaire"] * plat["quantite"]
        total_repas += plat["total"]

        for reservation in reservations:
            if reservation["id"] == plat["id_reservation"]:
                reservation["repas"].append(plat)
                reservation["total_repas"] += plat["total"]

    total_reservations = 0
    for reservation in reservations:
        nb_nuits = (reservation["date_depart"] - reservation["date_arrivee"]).days
        reservation["nb_nuits"] = nb_nuits
        reservation["total_sejour"] = reservation["prix_nuit"] * nb_nuits
        reservation["total"] = reservation["total_sejour"] + reservation["total_repas"]
        total_reservations += reservation["total_sejour"]

    total_general = total_reservations + total_repas

    return render_template("comptes/utilisateur.jinja",utilisateur=utilisateur,reservations=reservations,
                           total_reservations=total_reservations,total_repas=total_repas,total_general=total_general)