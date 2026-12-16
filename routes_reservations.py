from flask import Blueprint, render_template, request, redirect, url_for,flash, session, abort
import bd
from datetime import date
from routes_chambres import TYPES_CHAMBRE

bp_reservations = Blueprint("reservations", __name__)


def erreur_chambre(conn, id_chambre, arrivee, depart, clients, id_reservation=0):
    """Retourne un message d'erreur si la chambre ne peut pas être réservée, ou None si tout est correct."""
    chambre = bd.obtenir_chambre_verrouillee(conn, id_chambre)
    if not chambre or not chambre["disponible"]:
        return "Cette chambre n'est pas disponible."
    if clients > chambre["nb_personnes"]:
        return "Cette chambre est trop petite pour le nombre de clients."
    if not bd.chambre_est_libre(conn, id_chambre, arrivee, depart, id_reservation):
        return "Cette chambre est déjà réservée à ces dates."
    return None


@bp_reservations.route("/reserver")
def reserver():
    arrivee = request.args.get("arrivee", "")
    depart = request.args.get("depart", "")
    clients = request.args.get("clients", 1,type=int)
    type_chambre = request.args.get("type_chambre", "")
    return render_template("reservations/navigation.jinja", arrivee=arrivee, depart=depart, clients=clients,
                           type_chambre=type_chambre, types=TYPES_CHAMBRE)


@bp_reservations.route("/chambres", methods=["GET", "POST"])
def liste():
    arrivee = request.values.get("arrivee", "")
    depart = request.values.get("depart", "")
    clients = request.values.get("clients", 1, type=int)
    type_chambre = request.values.get("type_chambre", "")

    def retour(message):
        flash(message, "erreur")
        return redirect(url_for("reservations.reserver", arrivee=arrivee, depart=depart,
                                clients=clients, type_chambre=type_chambre))

    if not arrivee or not depart:
        return retour("Choisissez vos dates d'arrivée et de départ.")

    date_jour = date.fromisoformat(arrivee)
    if date_jour < date.today():
        return retour("La date d'arrivée ne peut pas être dans le passé.")

    if depart <= arrivee:
        return retour("La date de départ doit être après la date d'arrivée.")

    try:
        with bd.creer_connexion() as conn:
            chambres = bd.obtenir_liste_chambres(conn, arrivee, depart, clients, type_chambre)
    except Exception:
        return retour("Erreur serveur.")
    return render_template("reservations/chambres.jinja", chambres=chambres, arrivee=arrivee, depart=depart, clients=clients, type_chambre=type_chambre)

@bp_reservations.route("/reservations")
def reservations():
    id_chambre = request.args.get("id_chambre", type=int)
    arrivee = request.args.get("arrivee", "")
    depart = request.args.get("depart", "")
    clients = request.args.get("clients", 1, type=int)
    type_chambre = request.args.get("type_chambre", "")

    if "id_utilisateur" not in session:
        session["apres_connexion"] = url_for(
            "reservations.liste", arrivee=arrivee, depart=depart,
            clients=clients, type_chambre=type_chambre)
        flash("Connectez-vous pour réserver.", "erreur")
        return redirect(url_for("compte.page_connexion"))

    if session.get("est_admin"):
        flash("Un administrateur ne peut pas faire de réservation.", "danger")
        return redirect(url_for("reservations.liste", arrivee=arrivee, depart=depart,
                                clients=clients, type_chambre=type_chambre))

    def retour(message):
        flash(message, "erreur")
        return redirect(url_for("reservations.reserver", arrivee=arrivee, depart=depart,
                                clients=clients, type_chambre=type_chambre))

    try:
        date_arrivee = date.fromisoformat(arrivee)
        date_depart = date.fromisoformat(depart)
    except ValueError:
        return retour("Les dates d'arrivée et de départ sont invalides.")

    if date_arrivee < date.today():
        return retour("La date d'arrivée ne peut pas être dans le passé.")
    if date_depart <= date_arrivee:
        return retour("La date de départ doit être après la date d'arrivée.")
    if clients < 1:
        return retour("Le nombre de clients doit être d'au moins 1.")

    try:
        with bd.creer_connexion() as conn:
            erreur = erreur_chambre(conn, id_chambre, date_arrivee, date_depart, clients)
            if not erreur:
                bd.ajouter_reservation(conn, session["id_utilisateur"], id_chambre, date_arrivee, date_depart)
    except Exception:
        return retour("Erreur serveur.")

    if erreur:
        return retour(erreur)

    return redirect(url_for("compte.page_utilisateur"))

@bp_reservations.route("/reservations/<int:id_reservation>/annuler", methods=["POST"])
def annuler(id_reservation):
    id_utilisateur = session.get("id_utilisateur")
    with bd.creer_connexion() as conn:
        annulee = bd.annuler_reservation(conn, id_reservation, id_utilisateur)

    if annulee:
        flash("Réservation annulée.", "success")
    else:
        flash("Impossible d'annuler cette réservation.", "error")

    return redirect(url_for("compte.page_utilisateur"))

@bp_reservations.route("/admin/reservations", methods=["GET"])
def liste_reservations():
    if not session.get("est_admin"):
        abort(403)
    with bd.creer_connexion() as conn:
        reservations = bd.liste_reservation(conn)
    somme = 0
    for reservation in reservations:
        nb_nuits = (reservation["date_depart"] - reservation["date_arrivee"]).days
        total_sejour = reservation["prix_nuit"] * nb_nuits
        somme += total_sejour

    return render_template("reservations/liste_reservation.jinja", reservations=reservations, somme=somme)

@bp_reservations.route("/reservations/<int:id_reservation>/modifier", methods=["GET", "POST"])
def page_modifier_reservation(id_reservation):
    if "id_utilisateur" not in session:
        return redirect(url_for("compte.page_connexion"))

    type_chambre = request.args.get("type_chambre", "")

    with bd.creer_connexion() as conn:
        reservation = bd.recuperer_reservation(conn, id_reservation)
        if not reservation or reservation["utilisateur_id"] != session["id_utilisateur"]:
            abort(404)

        # Le nombre de clients n'est pas enregistré : on se base sur la capacité de la chambre actuelle
        clients = reservation["nb_personnes"]
        chambres = bd.recuperer_type_chambre(conn, type_chambre, reservation["date_arrivee"], reservation["date_depart"], id_reservation, clients)

        if request.method == "POST":
            id_chambre = request.form.get("chambre_id", type=int)
            erreur = erreur_chambre(conn, id_chambre, reservation["date_arrivee"], reservation["date_depart"], clients, id_reservation)
            if erreur:
                flash(erreur, "danger")
                return redirect(url_for("reservations.page_modifier_reservation", id_reservation=id_reservation))

            bd.modifier_chambre_reservation(conn, id_reservation, id_chambre)
            flash("Réservation modifiée.", "success")
            return redirect(url_for("compte.page_utilisateur"))

    return render_template("reservations/modifier_reservation.jinja", reservation=reservation, chambres=chambres, type_chambre=type_chambre, types=TYPES_CHAMBRE)