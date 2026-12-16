import types
import contextlib
import mysql.connector
import os

@contextlib.contextmanager
def creer_connexion():
    """Créer une connexion à la BD"""
    conn = mysql.connector.connect(
        user=os.getenv("BD_UTILISATEUR"),
        password=os.getenv("BD_MDP"),
        host=os.getenv("BD_SERVEUR"),
        database=os.getenv("BD_NOM_SCHEMA"),
        raise_on_warnings=True
    )

    conn.get_curseur = types.MethodType(get_curseur, conn)

    try:
        yield conn
    except Exception:
        conn.rollback()
        raise
    else:
        conn.commit()
    finally:
        conn.close()


@contextlib.contextmanager
def get_curseur(self):
    curseur = self.cursor(dictionary=True)
    try:
        yield curseur
    finally:
        curseur.close()


def utilisateur_existe(conn, courriel):
    """Retourne True si un utilisateur avec ce courriel existe déjà"""
    with conn.get_curseur() as curseur:
        curseur.execute(
            "SELECT id FROM utilisateurs WHERE email = %s",
            (courriel,)
        )
        resultat = curseur.fetchone()
        return resultat is not None


def obtenir_utilisateur_par_email(conn, courriel):
    """Retourne l'utilisateur correspondant à ce courriel (dict), ou None"""
    with conn.get_curseur() as curseur:
        curseur.execute(
            "SELECT * FROM utilisateurs WHERE email = %s",
            (courriel,)
        )
        return curseur.fetchone()


def ajouter_utilisateur(conn, courriel, mot_de_passe, nom, prenom, est_admin=0):
    with conn.get_curseur() as curseur:
        curseur.execute("""
            INSERT INTO utilisateurs (email, mot_de_passe, nom, prenom, est_admin)
            VALUES (%s, %s, %s, %s, 0)
        """, (courriel, mot_de_passe, nom, prenom))

def ajouter_chambre(conn, type_chambre, description, prix_nuit, image, nb_personnes, disponible=1):
    """Ajoute une nouvelle chambre dans la BD"""
    with conn.get_curseur() as curseur:
        curseur.execute("""
            INSERT INTO chambres (type_chambre, description, prix_nuit, image, nb_personnes, disponible)
            VALUES (%s, %s, %s, %s, %s, %s)
        """, (type_chambre, description, prix_nuit, image, nb_personnes, disponible))

def obtenir_chambres(conn):
    """Retourne la liste de toutes les chambres"""
    with conn.get_curseur() as curseur:
        curseur.execute("SELECT * FROM chambres")
        return curseur.fetchall()
def chercher_utilisateur(conn, courriel, mot_de_passe_hache):
    with conn.get_curseur() as curseur:
        curseur.execute(
            "SELECT * FROM utilisateurs WHERE email = %s AND mot_de_passe = %s",
            (courriel, mot_de_passe_hache)
        )
        utilisateur = curseur.fetchone()
        return utilisateur
def obtenir_utilisateur(conn, id_utilisateur):
    with conn.get_curseur() as curseur:
        curseur.execute(
            "SELECT * FROM utilisateurs WHERE id = %s",
            (id_utilisateur,)
        )
        return curseur.fetchone()

def obtenir_plats(conn):
    """Retourne tous les plats disponibles, classés par catégorie puis par nom"""
    with conn.get_curseur() as curseur:
        curseur.execute("SELECT * FROM plats WHERE disponible = 1 ORDER BY categorie, nom")
        return curseur.fetchall()


def obtenir_plats_par_ids(conn, ids):
    """Retourne les plats dont l'id est dans la liste"""
    if not ids:
        return []
    marqueurs = ", ".join(["%s"] * len(ids))
    with conn.get_curseur() as curseur:
        curseur.execute(
            f"SELECT * FROM plats WHERE disponible = 1 AND id IN ({marqueurs}) ORDER BY categorie, nom",
            tuple(ids)
        )
        return curseur.fetchall()

def creer_commande(conn, id_utilisateur, lignes, id_reservation):
    total = 0
    for id_plat, quantite, prix in lignes:
        total += quantite * prix
    with conn.get_curseur() as curseur:
        curseur.execute(
            "INSERT INTO commandes (id_utilisateur, total, id_reservation) VALUES (%s, %s, %s)",
            (id_utilisateur, total, id_reservation)
        )
        id_commande = curseur.lastrowid
        for id_plat, quantite, prix in lignes:
            curseur.execute(
                """INSERT INTO commande_plats (id_commande, id_plat, quantite, prix_unitaire)
                   VALUES (%s, %s, %s, %s)""",
                (id_commande, id_plat, quantite, prix)
            )
    return id_commande

def obtenir_commande(conn, id_commande, id_utilisateur):
    """Retourne la commande avec ses lignes, seulement si elle appartient à cet utilisateur"""
    with conn.get_curseur() as curseur:
        curseur.execute(
            "SELECT * FROM commandes WHERE id = %s AND id_utilisateur = %s",
            (id_commande, id_utilisateur)
        )
        commande = curseur.fetchone()
        if not commande:
            return None
        curseur.execute(
            """SELECT cp.quantite, cp.prix_unitaire, p.nom
               FROM commande_plats cp
               JOIN plats p ON p.id = cp.id_plat
               WHERE cp.id_commande = %s""",
            (id_commande,)
        )
        commande["lignes"] = curseur.fetchall()
        return commande


def payer_commande(conn, id_commande, id_utilisateur):
    """Passe la commande à 'payee'. Retourne le nombre de lignes modifiées (0 ou 1)."""
    with conn.get_curseur() as curseur:
        curseur.execute(
            """UPDATE commandes SET statut = 'payee'
               WHERE id = %s AND id_utilisateur = %s AND statut = 'en_attente'""",
            (id_commande, id_utilisateur)
        )
        return curseur.rowcount
def obtenir_liste_chambres(conn, arrivee, depart, clients, type_chambre=""):
    with conn.get_curseur() as curseur:
        curseur.execute("""SELECT c.* FROM chambres c WHERE c.disponible = 1 AND c.nb_personnes >= %s
              AND NOT EXISTS ( SELECT 1 FROM reservations r WHERE r.chambre_id = c.id
              AND r.date_arrivee < %s AND r.date_depart > %s )
              AND (%s = '' OR c.type_chambre = %s) ORDER BY c.prix_nuit """,
            (clients, depart, arrivee, type_chambre, type_chambre),
        )
        return curseur.fetchall()

def ajouter_reservation(conn, id_utilisateur, id_chambre, arrivee, depart):
    with conn.get_curseur() as curseur:
        curseur.execute(""" INSERT INTO reservations (utilisateur_id, chambre_id, date_arrivee, date_depart)
            VALUES (%s, %s, %s, %s) """
            , (id_utilisateur, id_chambre, arrivee, depart))

def obtenir_reservations_utilisateur(conn, id_utilisateur):
    with conn.get_curseur() as curseur:
        curseur.execute(""" SELECT r.id AS id, c.type_chambre, c.prix_nuit, r.date_arrivee, r.date_depart
               FROM reservations r JOIN chambres c ON c.id = r.chambre_id
               WHERE r.utilisateur_id = %s """, (id_utilisateur,))
        return curseur.fetchall()


def obtenir_tous_les_plats(conn):
    """Tous les plats, y compris ceux retirés du menu (pour l'admin)"""
    with conn.get_curseur() as curseur:
        curseur.execute("SELECT * FROM plats ORDER BY categorie, nom")
        return curseur.fetchall()


def ajouter_plat(conn, nom, description, prix, categorie, image=None):
    with conn.get_curseur() as curseur:
        curseur.execute(
            "INSERT INTO plats (nom, description, prix, categorie, image) VALUES (%s, %s, %s, %s, %s)",
            (nom, description, prix, categorie, image)
        )

def basculer_disponibilite_plat(conn, id_plat):
    """Retire le plat du menu s'il y est, le remet sinon"""
    with conn.get_curseur() as curseur:
        curseur.execute(
            "UPDATE plats SET disponible = 1 - disponible WHERE id = %s",
            (id_plat,)
        )
def annuler_reservation(conn, id_reservation, id_utilisateur):
    with conn.get_curseur() as curseur:
        curseur.execute( "DELETE FROM reservations WHERE id = %s AND utilisateur_id = %s",
            (id_reservation, id_utilisateur),
        )
        return curseur.rowcount > 0

def supprimer_reservations_passees(conn):
    with conn.get_curseur() as curseur:
        curseur.execute(
            """DELETE FROM reservations
               WHERE date_depart < CURDATE()"""
        )
        return curseur.rowcount

def obtenir_chambre(conn, id_chambre):
    with conn.get_curseur() as curseur:
        curseur.execute("SELECT * FROM chambres WHERE id = %s", (id_chambre,))
        return curseur.fetchone()


def obtenir_chambre_verrouillee(conn, id_chambre):
    """Retourne la chambre et la bloque jusqu'à la fin de la transaction,
    pour que deux clients ne puissent pas la réserver en même temps"""
    with conn.get_curseur() as curseur:
        curseur.execute("SELECT * FROM chambres WHERE id = %s FOR UPDATE", (id_chambre,))
        return curseur.fetchone()


def chambre_est_libre(conn, id_chambre, arrivee, depart, id_reservation=0):
    """Retourne True si aucune autre réservation de la chambre ne chevauche ces dates"""
    with conn.get_curseur() as curseur:
        curseur.execute(
            """SELECT id FROM reservations WHERE chambre_id = %s AND id != %s
               AND date_arrivee < %s AND date_depart > %s FOR UPDATE""",
            (id_chambre, id_reservation, depart, arrivee)
        )
        return len(curseur.fetchall()) == 0


def modifier_chambre(conn, id_chambre, type_chambre, description, prix_nuit,
                     nb_personnes, disponible, image=None):
    """Met à jour la chambre. L'image n'est changée que si une nouvelle est fournie."""
    with conn.get_curseur() as curseur:
        if image:
            curseur.execute(
                """UPDATE chambres
                   SET type_chambre = %s, description = %s, prix_nuit = %s,
                       nb_personnes = %s, disponible = %s, image = %s
                   WHERE id = %s""",
                (type_chambre, description, prix_nuit, nb_personnes, disponible, image, id_chambre)
            )
        else:
            curseur.execute(
                """UPDATE chambres
                   SET type_chambre = %s, description = %s, prix_nuit = %s,
                       nb_personnes = %s, disponible = %s
                   WHERE id = %s""",
                (type_chambre, description, prix_nuit, nb_personnes, disponible, id_chambre)
            )


def basculer_disponibilite_chambre(conn, id_chambre):
    """Retire la chambre de la liste des clients si elle y est, la remet sinon"""
    with conn.get_curseur() as curseur:
        curseur.execute(
            "UPDATE chambres SET disponible = 1 - disponible WHERE id = %s",
            (id_chambre,)
        )
def liste_reservation(conn):
    with conn.get_curseur() as curseur:
        curseur.execute(
            """SELECT *
               FROM reservations r
               JOIN utilisateurs u ON u.id = r.utilisateur_id
               JOIN chambres c ON c.id = r.chambre_id
               ORDER BY r.date_arrivee DESC"""
        )
        return curseur.fetchall()
def obtenir_plat(conn, id_plat):
    with conn.get_curseur() as curseur:
        curseur.execute("SELECT * FROM plats WHERE id = %s", (id_plat,))
        return curseur.fetchone()


def modifier_plat(conn, id_plat, nom, description, prix, categorie, image=None):
    """Met à jour le plat. L'image n'est changée que si une nouvelle est fournie."""
    with conn.get_curseur() as curseur:
        if image:
            curseur.execute(
                """UPDATE plats
                   SET nom = %s, description = %s, prix = %s, categorie = %s, image = %s
                   WHERE id = %s""",
                (nom, description, prix, categorie, image, id_plat)
            )
        else:
            curseur.execute(
                """UPDATE plats
                   SET nom = %s, description = %s, prix = %s, categorie = %s
                   WHERE id = %s""",
                (nom, description, prix, categorie, id_plat)
            )
def obtenir_clients(conn):
    with conn.get_curseur() as curseur:
        curseur.execute(
            "SELECT id, nom, prenom, email AS courriel, date_creation FROM utilisateurs WHERE est_admin = 0 ORDER BY nom, prenom"
        )
        return curseur.fetchall()


def obtenir_client(conn, id_client):
    with conn.get_curseur() as curseur:
        curseur.execute(
            "SELECT id, nom, prenom, email AS courriel, date_creation FROM utilisateurs WHERE id = %s AND est_admin = 0",
            (id_client,)
        )
        return curseur.fetchone()


def obtenir_sejours_client(conn, id_client):
    with conn.get_curseur() as curseur:
        curseur.execute(
            """SELECT r.date_arrivee, r.date_depart, c.type_chambre,
                      DATEDIFF(r.date_depart, r.date_arrivee) AS nb_nuits
               FROM reservations r
               JOIN chambres c ON c.id = r.chambre_id
               WHERE r.utilisateur_id = %s
               ORDER BY r.date_arrivee DESC""",
            (id_client,)
        )
        return curseur.fetchall()


def obtenir_commandes_client(conn, id_client):
    with conn.get_curseur() as curseur:
        curseur.execute(
            """SELECT id, statut, date_commande
               FROM commandes
               WHERE id_utilisateur = %s
               ORDER BY date_commande DESC""",
            (id_client,)
        )
        commandes = curseur.fetchall()

        for commande in commandes:
            curseur.execute(
                """SELECT cp.quantite, p.nom
                   FROM commande_plats cp
                   JOIN plats p ON p.id = cp.id_plat
                   WHERE cp.id_commande = %s""",
                (commande["id"],)
            )
            commande["plats"] = curseur.fetchall()

        return commandes

def recuperer_reservation(conn, id_reservation):
    with conn.get_curseur() as curseur:
        curseur.execute( """SELECT * FROM chambres, utilisateurs, reservations
               WHERE reservations.chambre_id = chambres.id
               AND reservations.utilisateur_id = utilisateurs.id
               AND reservations.id = %s""", (id_reservation,)
        )
        return curseur.fetchone()
def chambre_est_reservee(conn, id_chambre):
    with conn.get_curseur() as curseur:
        curseur.execute(
            "SELECT COUNT(*) AS nb FROM reservations WHERE chambre_id = %s",
            (id_chambre,)
        )
        return curseur.fetchone()["nb"] > 0

def recuperer_type_chambre(conn, type_chambre, arrivee, depart, id_reservation, nb_personnes=1):
    with conn.get_curseur() as curseur:
        curseur.execute(
            """SELECT * FROM chambres WHERE (%s = '' OR type_chambre = %s)
               AND disponible = 1 AND nb_personnes >= %s AND NOT EXISTS (SELECT 1 FROM reservations WHERE reservations.chambre_id = chambres.id
               AND reservations.id != %s AND reservations.date_arrivee < %s AND reservations.date_depart > %s )
               ORDER BY prix_nuit""",
            (type_chambre, type_chambre, nb_personnes, id_reservation, depart, arrivee)
        )
        return curseur.fetchall()

def modifier_chambre_reservation(conn, id_reservation, id_chambre):
    with conn.get_curseur() as curseur:
        curseur.execute( "UPDATE reservations SET chambre_id = %s WHERE id = %s", (id_chambre, id_reservation)
        )

def obtenir_repas_utilisateur(conn, id_utilisateur):
    with conn.get_curseur() as curseur:
        curseur.execute( """SELECT commandes.id AS id_commande, commandes.id_reservation,
          commandes.date_commande, commandes.statut, plats.nom, commande_plats.quantite, 
          commande_plats.prix_unitaire FROM commandes JOIN commande_plats ON commande_plats.id_commande = commandes.id
          JOIN plats ON plats.id = commande_plats.id_plat WHERE commandes.id_utilisateur = %s
               ORDER BY commandes.date_commande DESC""",
            (id_utilisateur,)
        )
        return curseur.fetchall()
