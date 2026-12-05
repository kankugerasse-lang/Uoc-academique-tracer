# -*- coding: utf-8 -*-
# ====================================================================
#  UOC ACADEMIC TRACKER - prototype phase 1 (Android / Pydroid 3 / APK)
#  Université Orthodoxe au Congo - Campus de Kananga
#  Lancer avec le bouton jaune "Play" de Pydroid 3 (bibliothèque Kivy).
#  Toutes les données incluses sont FICTIVES (démonstration).
# ====================================================================

import os
import csv
import sqlite3
import hashlib
import hmac
import secrets
import random
import datetime

APP_NOM = "UOC ACADEMIC TRACKER"
VERSION = "0.2.0 (prototype phase 1)"


def _dossier_app():
    try:
        d = os.path.dirname(os.path.abspath(__file__))
    except NameError:
        d = os.getcwd()
    if not os.access(d, os.W_OK):
        d = os.path.expanduser("~")
    return d


DOSSIER = _dossier_app()
DB_PATH = os.path.join(DOSSIER, "uoc_tracker.db")
EXPORT_DIR = os.path.join(DOSSIER, "uoc_exports")
SAUVEGARDE_DIR = os.path.join(DOSSIER, "uoc_sauvegardes")

# Dans l'APK (python-for-android), le dossier du programme est caché.
# La base reste dans ce dossier privé (protection des données), mais les
# rapports et sauvegardes vont dans Documents/UOC, visible par l'utilisateur.
EST_APK = "ANDROID_ARGUMENT" in os.environ
DOSSIER_PUBLIC_ANDROID = "/storage/emulated/0/Documents/UOC"


def _dossier_inscriptible(d):
    try:
        os.makedirs(d, exist_ok=True)
        essai = os.path.join(d, ".essai_ecriture")
        with open(essai, "w") as f:
            f.write("ok")
        os.remove(essai)
        return True
    except OSError:
        return False


def preparer_dossiers():
    """Choisit où enregistrer rapports et sauvegardes."""
    global EXPORT_DIR, SAUVEGARDE_DIR
    if EST_APK and _dossier_inscriptible(DOSSIER_PUBLIC_ANDROID):
        EXPORT_DIR = os.path.join(DOSSIER_PUBLIC_ANDROID, "rapports")
        SAUVEGARDE_DIR = os.path.join(DOSSIER_PUBLIC_ANDROID, "sauvegardes")
    else:
        EXPORT_DIR = os.path.join(DOSSIER, "uoc_exports")
        SAUVEGARDE_DIR = os.path.join(DOSSIER, "uoc_sauvegardes")

ROLES = {
    "admin": "Administrateur",
    "secretaire": "Secrétaire académique",
    "resp_faculte": "Responsable de faculté",
    "agent": "Agent académique",
}

# Droits par rôle (à ajuster si l'UOC répartit les tâches autrement)
PERMISSIONS = {
    "admin": {"etudiants_lire", "etudiants_ecrire", "etudiants_supprimer",
              "ue_gerer", "resultats_saisir", "alertes", "rapports",
              "utilisateurs", "parametres", "sauvegarde"},
    "secretaire": {"etudiants_lire", "etudiants_ecrire", "ue_gerer",
                   "resultats_saisir", "alertes", "rapports"},
    "resp_faculte": {"etudiants_lire", "alertes", "rapports"},
    "agent": {"etudiants_lire", "etudiants_ecrire", "resultats_saisir"},
}

NIVEAUX = {0: "Aucun risque détecté", 1: "Risque faible",
           2: "Risque modéré", 3: "Risque élevé"}

# Valeurs PAR DÉFAUT : elles ne sont pas le règlement officiel de l'UOC.
# L'administrateur doit les remplacer dans l'écran Paramètres.
PARAMETRES_DEFAUT = [
    ("note_maximale", 20, "Note maximale"),
    ("note_validation", 10, "Note minimale pour valider une UE"),
    ("credits_nc_modere", 10, "Crédits non capitalisés : seuil risque modéré"),
    ("credits_nc_eleve", 20, "Crédits non capitalisés : seuil risque élevé"),
    ("ue_nv_modere", 2, "UE non validées : seuil risque modéré"),
    ("ue_nv_eleve", 4, "UE non validées : seuil risque élevé"),
    ("dettes_modere", 1, "Crédits en retard (années antérieures) : seuil modéré"),
    ("dettes_eleve", 12, "Crédits en retard (années antérieures) : seuil élevé"),
    ("taux_modere", 75, "Taux de réussite (%) sous lequel : risque modéré"),
    ("taux_eleve", 50, "Taux de réussite (%) sous lequel : risque élevé"),
]

SCHEMA = """
CREATE TABLE IF NOT EXISTS facultes(
    id INTEGER PRIMARY KEY, nom TEXT NOT NULL UNIQUE);
CREATE TABLE IF NOT EXISTS departements(
    id INTEGER PRIMARY KEY,
    faculte_id INTEGER NOT NULL REFERENCES facultes(id),
    nom TEXT NOT NULL, UNIQUE(faculte_id, nom));
CREATE TABLE IF NOT EXISTS promotions(
    id INTEGER PRIMARY KEY,
    departement_id INTEGER NOT NULL REFERENCES departements(id),
    nom TEXT NOT NULL, ordre INTEGER NOT NULL,
    UNIQUE(departement_id, nom), UNIQUE(departement_id, ordre));
CREATE TABLE IF NOT EXISTS annees(
    id INTEGER PRIMARY KEY, libelle TEXT NOT NULL UNIQUE,
    en_cours INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS semestres(
    id INTEGER PRIMARY KEY, numero INTEGER NOT NULL UNIQUE,
    libelle TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS ue(
    id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE,
    intitule TEXT NOT NULL, credits INTEGER NOT NULL CHECK(credits > 0),
    promotion_id INTEGER NOT NULL REFERENCES promotions(id),
    semestre INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS etudiants(
    id INTEGER PRIMARY KEY, matricule TEXT NOT NULL UNIQUE,
    nom TEXT NOT NULL, postnom TEXT, prenom TEXT NOT NULL,
    sexe TEXT NOT NULL CHECK(sexe IN ('M','F')),
    promotion_id INTEGER NOT NULL REFERENCES promotions(id),
    annee_id INTEGER NOT NULL REFERENCES annees(id),
    date_inscription TEXT NOT NULL,
    archive INTEGER NOT NULL DEFAULT 0, demo INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS resultats(
    id INTEGER PRIMARY KEY,
    etudiant_id INTEGER NOT NULL REFERENCES etudiants(id) ON DELETE CASCADE,
    ue_id INTEGER NOT NULL REFERENCES ue(id),
    annee_id INTEGER NOT NULL REFERENCES annees(id),
    session INTEGER NOT NULL CHECK(session IN (1,2)),
    note REAL NOT NULL, date_saisie TEXT NOT NULL, saisi_par TEXT,
    UNIQUE(etudiant_id, ue_id, annee_id, session));
CREATE TABLE IF NOT EXISTS utilisateurs(
    id INTEGER PRIMARY KEY, login TEXT NOT NULL UNIQUE,
    nom TEXT NOT NULL, role TEXT NOT NULL,
    faculte_id INTEGER REFERENCES facultes(id),
    sel TEXT NOT NULL, hash TEXT NOT NULL,
    actif INTEGER NOT NULL DEFAULT 1,
    doit_changer INTEGER NOT NULL DEFAULT 0,
    demo INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS parametres(
    cle TEXT PRIMARY KEY, valeur TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS journal(
    id INTEGER PRIMARY KEY, date TEXT NOT NULL, utilisateur TEXT,
    action TEXT NOT NULL, details TEXT);
"""


class ErreurValidation(ValueError):
    """Erreur affichée telle quelle à l'utilisateur."""


# ------------------------------------------------------------------
#  Outils généraux
# ------------------------------------------------------------------
def maintenant():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def fmt(x):
    """Affiche 12.0 comme 12 et 12.5 comme 12.5."""
    if x is None:
        return "-"
    if float(x) == int(x):
        return str(int(x))
    return ("%.2f" % x).rstrip("0").rstrip(".")


def connexion_db(chemin=None):
    conn = sqlite3.connect(chemin or DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def journaliser(conn, utilisateur, action, details=""):
    conn.execute("INSERT INTO journal(date, utilisateur, action, details) "
                 "VALUES (?,?,?,?)", (maintenant(), utilisateur, action, details))
    conn.commit()


def lire_journal(conn, limite=50):
    return [dict(r) for r in conn.execute(
        "SELECT * FROM journal ORDER BY id DESC LIMIT ?", (limite,))]


# ------------------------------------------------------------------
#  Mots de passe (jamais stockés en clair : PBKDF2-SHA256 + sel)
# ------------------------------------------------------------------
ITERATIONS = 100000


def hacher_mdp(mdp, sel=None):
    if sel is None:
        sel = secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac("sha256", mdp.encode("utf-8"),
                            bytes.fromhex(sel), ITERATIONS)
    return sel, h.hex()


def verifier_mdp(mdp, sel, hash_attendu):
    _, h = hacher_mdp(mdp, sel)
    return hmac.compare_digest(h, hash_attendu)


def controler_mdp(mdp):
    if len(mdp) < 8:
        raise ErreurValidation("Le mot de passe doit contenir au moins 8 caractères.")
    if not any(c.isalpha() for c in mdp) or not any(c.isdigit() for c in mdp):
        raise ErreurValidation("Le mot de passe doit contenir des lettres et des chiffres.")


# ------------------------------------------------------------------
#  Initialisation
# ------------------------------------------------------------------
def creer_schema(conn):
    conn.executescript(SCHEMA)
    for cle, valeur, _ in PARAMETRES_DEFAUT:
        conn.execute("INSERT OR IGNORE INTO parametres(cle, valeur) VALUES (?,?)",
                     (cle, str(valeur)))
    for n in (1, 2):
        conn.execute("INSERT OR IGNORE INTO semestres(numero, libelle) VALUES (?,?)",
                     (n, "Semestre %d" % n))
    conn.commit()


def initialiser(conn):
    """Crée les tables ; ajoute les données de démo si la base est vide."""
    creer_schema(conn)
    nb = conn.execute("SELECT COUNT(*) FROM utilisateurs").fetchone()[0]
    if nb == 0:
        generer_donnees_demo(conn)


# ------------------------------------------------------------------
#  Paramètres
# ------------------------------------------------------------------
def lire_parametres(conn):
    p = {cle: float(v) for cle, v, _ in PARAMETRES_DEFAUT}
    for r in conn.execute("SELECT cle, valeur FROM parametres"):
        try:
            p[r["cle"]] = float(r["valeur"])
        except ValueError:
            pass
    return p


def enregistrer_parametres(conn, valeurs, utilisateur):
    p = lire_parametres(conn)
    for cle, v in valeurs.items():
        try:
            p[cle] = float(str(v).replace(",", "."))
        except ValueError:
            raise ErreurValidation("Valeur invalide pour « %s »." % cle)
        if p[cle] < 0:
            raise ErreurValidation("Les valeurs négatives ne sont pas permises.")
    if p["note_maximale"] <= 0 or p["note_validation"] > p["note_maximale"]:
        raise ErreurValidation("La note de validation doit être inférieure ou égale à la note maximale.")
    for a, b in (("credits_nc_modere", "credits_nc_eleve"),
                 ("ue_nv_modere", "ue_nv_eleve"),
                 ("dettes_modere", "dettes_eleve")):
        if p[a] > p[b]:
            raise ErreurValidation("Le seuil « modéré » doit être inférieur ou égal au seuil « élevé ».")
    if p["taux_eleve"] > p["taux_modere"] or p["taux_modere"] > 100:
        raise ErreurValidation("Taux : seuil élevé <= seuil modéré <= 100.")
    for cle in valeurs:
        conn.execute("INSERT OR REPLACE INTO parametres(cle, valeur) VALUES (?,?)",
                     (cle, str(p[cle])))
    conn.commit()
    journaliser(conn, utilisateur, "Paramètres modifiés",
                ", ".join("%s=%s" % (k, fmt(p[k])) for k in valeurs))


# ------------------------------------------------------------------
#  Utilisateurs
# ------------------------------------------------------------------
def creer_utilisateur(conn, login, nom, role, mdp, faculte_id=None,
                      doit_changer=1, demo=0, auteur="systeme"):
    login = (login or "").strip().lower()
    nom = (nom or "").strip()
    if not login or not nom:
        raise ErreurValidation("Identifiant et nom sont obligatoires.")
    if role not in ROLES:
        raise ErreurValidation("Rôle inconnu.")
    if role == "resp_faculte" and not faculte_id:
        raise ErreurValidation("Choisissez la faculté du responsable.")
    if not demo:
        controler_mdp(mdp)
    if conn.execute("SELECT 1 FROM utilisateurs WHERE login=?", (login,)).fetchone():
        raise ErreurValidation("Cet identifiant existe déjà.")
    sel, h = hacher_mdp(mdp)
    conn.execute("INSERT INTO utilisateurs(login, nom, role, faculte_id, sel, hash, "
                 "doit_changer, demo) VALUES (?,?,?,?,?,?,?,?)",
                 (login, nom, role, faculte_id if role == "resp_faculte" else None,
                  sel, h, doit_changer, demo))
    conn.commit()
    journaliser(conn, auteur, "Utilisateur créé", "%s (%s)" % (login, ROLES[role]))


def authentifier(conn, login, mdp):
    r = conn.execute("SELECT * FROM utilisateurs WHERE login=?",
                     ((login or "").strip().lower(),)).fetchone()
    if r is None or not r["actif"]:
        return None
    if not verifier_mdp(mdp, r["sel"], r["hash"]):
        return None
    return dict(r)


def changer_mdp(conn, user_id, nouveau, auteur, obliger_changement=0):
    controler_mdp(nouveau)
    sel, h = hacher_mdp(nouveau)
    conn.execute("UPDATE utilisateurs SET sel=?, hash=?, doit_changer=? WHERE id=?",
                 (sel, h, obliger_changement, user_id))
    conn.commit()
    journaliser(conn, auteur, "Mot de passe modifié", "utilisateur #%d" % user_id)


def lister_utilisateurs(conn):
    return [dict(r) for r in conn.execute(
        "SELECT u.*, f.nom AS faculte FROM utilisateurs u "
        "LEFT JOIN facultes f ON f.id = u.faculte_id ORDER BY u.login")]


def basculer_actif(conn, user_id, auteur_row):
    u = conn.execute("SELECT * FROM utilisateurs WHERE id=?", (user_id,)).fetchone()
    if u is None:
        raise ErreurValidation("Utilisateur introuvable.")
    if u["id"] == auteur_row["id"]:
        raise ErreurValidation("Vous ne pouvez pas désactiver votre propre compte.")
    if u["actif"] and u["role"] == "admin":
        n = conn.execute("SELECT COUNT(*) FROM utilisateurs WHERE role='admin' AND actif=1").fetchone()[0]
        if n <= 1:
            raise ErreurValidation("Il doit rester au moins un administrateur actif.")
    conn.execute("UPDATE utilisateurs SET actif=? WHERE id=?", (0 if u["actif"] else 1, user_id))
    conn.commit()
    journaliser(conn, auteur_row["login"],
                "Compte désactivé" if u["actif"] else "Compte activé", u["login"])


# ------------------------------------------------------------------
#  Structure académique
# ------------------------------------------------------------------
def _texte_obligatoire(v, nom):
    v = (v or "").strip()
    if not v:
        raise ErreurValidation("Le champ « %s » est obligatoire." % nom)
    return v


def _inserer(conn, sql, params, auteur, action, details):
    try:
        conn.execute(sql, params)
        conn.commit()
    except sqlite3.IntegrityError:
        conn.rollback()
        raise ErreurValidation("Cet élément existe déjà ou une donnée est invalide.")
    journaliser(conn, auteur, action, details)


def ajouter_faculte(conn, nom, auteur):
    nom = _texte_obligatoire(nom, "Nom")
    _inserer(conn, "INSERT INTO facultes(nom) VALUES (?)", (nom,), auteur,
             "Faculté ajoutée", nom)


def ajouter_departement(conn, faculte_id, nom, auteur):
    nom = _texte_obligatoire(nom, "Nom")
    if not faculte_id:
        raise ErreurValidation("Choisissez une faculté.")
    _inserer(conn, "INSERT INTO departements(faculte_id, nom) VALUES (?,?)",
             (faculte_id, nom), auteur, "Département ajouté", nom)


def ajouter_promotion(conn, departement_id, nom, ordre, auteur):
    nom = _texte_obligatoire(nom, "Nom")
    if not departement_id:
        raise ErreurValidation("Choisissez un département.")
    try:
        ordre = int(ordre)
        assert ordre >= 1
    except Exception:
        raise ErreurValidation("Le niveau doit être un nombre entier (1 = première année).")
    _inserer(conn, "INSERT INTO promotions(departement_id, nom, ordre) VALUES (?,?,?)",
             (departement_id, nom, ordre), auteur, "Promotion ajoutée", nom)


def ajouter_annee(conn, libelle, auteur):
    libelle = _texte_obligatoire(libelle, "Année")
    parts = libelle.split("-")
    if len(parts) != 2 or not all(p.isdigit() and len(p) == 4 for p in parts) \
            or int(parts[1]) != int(parts[0]) + 1:
        raise ErreurValidation("Format attendu : 2025-2026")
    _inserer(conn, "INSERT INTO annees(libelle) VALUES (?)", (libelle,), auteur,
             "Année académique ajoutée", libelle)


def definir_annee_en_cours(conn, annee_id, auteur):
    conn.execute("UPDATE annees SET en_cours = CASE WHEN id=? THEN 1 ELSE 0 END", (annee_id,))
    conn.commit()
    journaliser(conn, auteur, "Année en cours modifiée", "#%d" % annee_id)


def ajouter_semestre(conn, numero, libelle, auteur):
    try:
        numero = int(numero)
        assert numero >= 1
    except Exception:
        raise ErreurValidation("Numéro de semestre invalide.")
    libelle = (libelle or "").strip() or "Semestre %d" % numero
    _inserer(conn, "INSERT INTO semestres(numero, libelle) VALUES (?,?)",
             (numero, libelle), auteur, "Semestre ajouté", libelle)


def lister_facultes(conn):
    return [dict(r) for r in conn.execute("SELECT * FROM facultes ORDER BY nom")]


def lister_departements(conn, faculte_id=None):
    sql = ("SELECT d.*, f.nom AS faculte FROM departements d "
           "JOIN facultes f ON f.id = d.faculte_id")
    params = ()
    if faculte_id:
        sql += " WHERE d.faculte_id = ?"
        params = (faculte_id,)
    return [dict(r) for r in conn.execute(sql + " ORDER BY f.nom, d.nom", params)]


def lister_promotions(conn, faculte_id=None):
    sql = ("SELECT p.*, d.nom AS departement, d.faculte_id, f.nom AS faculte "
           "FROM promotions p JOIN departements d ON d.id = p.departement_id "
           "JOIN facultes f ON f.id = d.faculte_id")
    params = ()
    if faculte_id:
        sql += " WHERE d.faculte_id = ?"
        params = (faculte_id,)
    rows = [dict(r) for r in conn.execute(sql + " ORDER BY f.nom, d.nom, p.ordre", params)]
    vus = set()
    for r in rows:
        lib = "%s - %s" % (r["nom"], r["departement"])
        if lib in vus:
            lib += " #%d" % r["id"]
        vus.add(lib)
        r["libelle"] = lib
    return rows


def lister_annees(conn):
    return [dict(r) for r in conn.execute("SELECT * FROM annees ORDER BY libelle")]


def annee_en_cours(conn):
    r = conn.execute("SELECT * FROM annees WHERE en_cours=1").fetchone()
    if r is None:
        r = conn.execute("SELECT * FROM annees ORDER BY libelle DESC LIMIT 1").fetchone()
    return dict(r) if r else None


def lister_semestres(conn):
    return [dict(r) for r in conn.execute("SELECT * FROM semestres ORDER BY numero")]


# ------------------------------------------------------------------
#  Unités d'enseignement
# ------------------------------------------------------------------
def _valider_ue(conn, intitule, credits, semestre):
    intitule = _texte_obligatoire(intitule, "Intitulé")
    try:
        credits = int(credits)
        assert credits > 0
    except Exception:
        raise ErreurValidation("Les crédits doivent être un nombre entier positif.")
    if conn.execute("SELECT 1 FROM semestres WHERE numero=?", (semestre,)).fetchone() is None:
        raise ErreurValidation("Semestre inconnu.")
    return intitule, credits


def ajouter_ue(conn, code, intitule, credits, promotion_id, semestre, auteur):
    code = _texte_obligatoire(code, "Code").upper()
    if not promotion_id:
        raise ErreurValidation("Choisissez une promotion.")
    intitule, credits = _valider_ue(conn, intitule, credits, semestre)
    _inserer(conn, "INSERT INTO ue(code, intitule, credits, promotion_id, semestre) "
             "VALUES (?,?,?,?,?)", (code, intitule, credits, promotion_id, semestre),
             auteur, "UE ajoutée", "%s (%d crédits)" % (code, credits))


def modifier_ue(conn, ue_id, intitule, credits, semestre, auteur):
    intitule, credits = _valider_ue(conn, intitule, credits, semestre)
    conn.execute("UPDATE ue SET intitule=?, credits=?, semestre=? WHERE id=?",
                 (intitule, credits, semestre, ue_id))
    conn.commit()
    journaliser(conn, auteur, "UE modifiée", "#%d : %s, %d crédits" % (ue_id, intitule, credits))


def supprimer_ue(conn, ue_id, auteur):
    if conn.execute("SELECT 1 FROM resultats WHERE ue_id=?", (ue_id,)).fetchone():
        raise ErreurValidation("Impossible : des notes existent pour cette UE.")
    code = conn.execute("SELECT code FROM ue WHERE id=?", (ue_id,)).fetchone()
    conn.execute("DELETE FROM ue WHERE id=?", (ue_id,))
    conn.commit()
    journaliser(conn, auteur, "UE supprimée", code[0] if code else "#%d" % ue_id)


def lister_ue(conn, promotion_id=None, faculte_id=None):
    sql = ("SELECT u.*, p.nom AS promotion, p.ordre, d.nom AS departement, d.faculte_id "
           "FROM ue u JOIN promotions p ON p.id = u.promotion_id "
           "JOIN departements d ON d.id = p.departement_id WHERE 1=1")
    params = []
    if promotion_id:
        sql += " AND u.promotion_id = ?"
        params.append(promotion_id)
    if faculte_id:
        sql += " AND d.faculte_id = ?"
        params.append(faculte_id)
    return [dict(r) for r in conn.execute(
        sql + " ORDER BY d.nom, p.ordre, u.semestre, u.code", params)]


# ------------------------------------------------------------------
#  Étudiants
# ------------------------------------------------------------------
SQL_ETUDIANTS = """
SELECT e.*, p.nom AS promotion, p.ordre, d.id AS departement_id, d.nom AS departement,
       f.id AS faculte_id, f.nom AS faculte, a.libelle AS annee
FROM etudiants e
JOIN promotions p ON p.id = e.promotion_id
JOIN departements d ON d.id = p.departement_id
JOIN facultes f ON f.id = d.faculte_id
JOIN annees a ON a.id = e.annee_id
"""


def lister_etudiants(conn, recherche="", faculte_id=None, promotion_id=None,
                     annee_id=None, archives=False):
    sql = SQL_ETUDIANTS + " WHERE e.archive = ?"
    params = [1 if archives else 0]
    if recherche:
        sql += (" AND (e.matricule LIKE ? OR e.nom LIKE ? OR e.postnom LIKE ? "
                "OR e.prenom LIKE ?)")
        motif = "%" + recherche.strip() + "%"
        params += [motif] * 4
    if faculte_id:
        sql += " AND f.id = ?"
        params.append(faculte_id)
    if promotion_id:
        sql += " AND p.id = ?"
        params.append(promotion_id)
    if annee_id:
        sql += " AND a.id = ?"
        params.append(annee_id)
    sql += " ORDER BY e.nom, e.postnom, e.prenom"
    return [dict(r) for r in conn.execute(sql, params)]


def obtenir_etudiant(conn, etudiant_id):
    r = conn.execute(SQL_ETUDIANTS + " WHERE e.id = ?", (etudiant_id,)).fetchone()
    return dict(r) if r else None


def obtenir_etudiant_par_matricule(conn, matricule):
    r = conn.execute(SQL_ETUDIANTS + " WHERE e.matricule = ?",
                     ((matricule or "").strip().upper(),)).fetchone()
    return dict(r) if r else None


def enregistrer_etudiant(conn, d, auteur, etudiant_id=None):
    """d : dict avec matricule, nom, postnom, prenom, sexe, promotion_id,
    annee_id, date_inscription. Retourne l'id."""
    matricule = _texte_obligatoire(d.get("matricule"), "Matricule").upper()
    nom = _texte_obligatoire(d.get("nom"), "Nom").upper()
    postnom = (d.get("postnom") or "").strip().upper()
    prenom = _texte_obligatoire(d.get("prenom"), "Prénom").title()
    sexe = (d.get("sexe") or "").strip().upper()[:1]
    if sexe not in ("M", "F"):
        raise ErreurValidation("Le sexe doit être M ou F.")
    if not d.get("promotion_id"):
        raise ErreurValidation("Choisissez la promotion.")
    if not d.get("annee_id"):
        raise ErreurValidation("Choisissez l'année académique.")
    date = (d.get("date_inscription") or "").strip()
    try:
        datetime.datetime.strptime(date, "%Y-%m-%d")
    except ValueError:
        raise ErreurValidation("Date d'inscription invalide (format AAAA-MM-JJ).")
    autre = conn.execute("SELECT id FROM etudiants WHERE matricule=?", (matricule,)).fetchone()
    if autre and autre[0] != etudiant_id:
        raise ErreurValidation("Ce matricule est déjà utilisé.")
    valeurs = (matricule, nom, postnom, prenom, sexe, d["promotion_id"], d["annee_id"], date)
    if etudiant_id:
        conn.execute("UPDATE etudiants SET matricule=?, nom=?, postnom=?, prenom=?, sexe=?, "
                     "promotion_id=?, annee_id=?, date_inscription=? WHERE id=?",
                     valeurs + (etudiant_id,))
        action = "Étudiant modifié"
    else:
        cur = conn.execute("INSERT INTO etudiants(matricule, nom, postnom, prenom, sexe, "
                           "promotion_id, annee_id, date_inscription) VALUES (?,?,?,?,?,?,?,?)",
                           valeurs)
        etudiant_id = cur.lastrowid
        action = "Étudiant ajouté"
    conn.commit()
    journaliser(conn, auteur, action, matricule)
    return etudiant_id


def archiver_etudiant(conn, etudiant_id, archive, auteur):
    conn.execute("UPDATE etudiants SET archive=? WHERE id=?", (1 if archive else 0, etudiant_id))
    conn.commit()
    journaliser(conn, auteur, "Dossier archivé" if archive else "Dossier désarchivé",
                "#%d" % etudiant_id)


def supprimer_etudiant(conn, etudiant_id, auteur):
    e = obtenir_etudiant(conn, etudiant_id)
    conn.execute("DELETE FROM etudiants WHERE id=?", (etudiant_id,))
    conn.commit()
    journaliser(conn, auteur, "Dossier supprimé", e["matricule"] if e else "#%d" % etudiant_id)


# ------------------------------------------------------------------
#  Résultats
# ------------------------------------------------------------------
def enregistrer_resultat(conn, etudiant_id, ue_id, annee_id, session, note, auteur):
    p = lire_parametres(conn)
    try:
        note = float(str(note).replace(",", "."))
    except ValueError:
        raise ErreurValidation("La note doit être un nombre.")
    if note < 0 or note > p["note_maximale"]:
        raise ErreurValidation("La note doit être comprise entre 0 et %s." % fmt(p["note_maximale"]))
    if int(session) not in (1, 2):
        raise ErreurValidation("Session invalide.")
    e = obtenir_etudiant(conn, etudiant_id)
    if e is None:
        raise ErreurValidation("Étudiant introuvable.")
    ids = {u["id"] for u in ue_du_cursus(charger_contexte(conn), e["promotion_id"])}
    if ue_id not in ids:
        raise ErreurValidation("Cette UE ne fait pas partie du parcours de l'étudiant.")
    conn.execute("INSERT INTO resultats(etudiant_id, ue_id, annee_id, session, note, "
                 "date_saisie, saisi_par) VALUES (?,?,?,?,?,?,?) "
                 "ON CONFLICT(etudiant_id, ue_id, annee_id, session) DO UPDATE SET "
                 "note=excluded.note, date_saisie=excluded.date_saisie, "
                 "saisi_par=excluded.saisi_par",
                 (etudiant_id, ue_id, annee_id, int(session), note, maintenant(), auteur))
    conn.commit()
    code = conn.execute("SELECT code FROM ue WHERE id=?", (ue_id,)).fetchone()[0]
    journaliser(conn, auteur, "Note enregistrée",
                "%s - %s - session %s : %s" % (e["matricule"], code, session, fmt(note)))


def supprimer_resultat(conn, resultat_id, auteur):
    r = conn.execute("SELECT r.*, u.code, e.matricule FROM resultats r JOIN ue u ON u.id=r.ue_id "
                     "JOIN etudiants e ON e.id=r.etudiant_id WHERE r.id=?", (resultat_id,)).fetchone()
    conn.execute("DELETE FROM resultats WHERE id=?", (resultat_id,))
    conn.commit()
    if r:
        journaliser(conn, auteur, "Note supprimée",
                    "%s - %s : %s" % (r["matricule"], r["code"], fmt(r["note"])))


def historique(conn, etudiant_id):
    return [dict(r) for r in conn.execute(
        "SELECT r.*, u.code, u.intitule, u.credits, u.semestre, a.libelle AS annee "
        "FROM resultats r JOIN ue u ON u.id = r.ue_id JOIN annees a ON a.id = r.annee_id "
        "WHERE r.etudiant_id = ? ORDER BY a.libelle, u.semestre, u.code, r.session",
        (etudiant_id,))]


# ------------------------------------------------------------------
#  CALCUL DES CRÉDITS (cœur du projet)
# ------------------------------------------------------------------
def charger_contexte(conn):
    """Charge en mémoire tout ce qu'il faut pour calculer les bilans."""
    params = lire_parametres(conn)
    promos = {r["id"]: dict(r) for r in conn.execute(
        "SELECT id, departement_id, nom, ordre FROM promotions")}
    ue_par_promo = {}
    for r in conn.execute("SELECT * FROM ue"):
        ue_par_promo.setdefault(r["promotion_id"], []).append(dict(r))
    notes = {}
    for r in conn.execute("SELECT etudiant_id, ue_id, MAX(note) AS n "
                          "FROM resultats GROUP BY etudiant_id, ue_id"):
        notes[(r["etudiant_id"], r["ue_id"])] = r["n"]
    return {"params": params, "promos": promos,
            "ue_par_promo": ue_par_promo, "notes": notes}


def ue_du_cursus(ctx, promotion_id):
    """UE de la promotion actuelle + UE des promotions antérieures
    du même département (niveau inférieur)."""
    p = ctx["promos"].get(promotion_id)
    if p is None:
        return []
    liste = []
    for pid, pr in ctx["promos"].items():
        if pr["departement_id"] == p["departement_id"] and pr["ordre"] <= p["ordre"]:
            for u in ctx["ue_par_promo"].get(pid, []):
                d = dict(u)
                d["promo_nom"] = pr["nom"]
                d["promo_ordre"] = pr["ordre"]
                d["anterieure"] = pr["ordre"] < p["ordre"]
                liste.append(d)
    liste.sort(key=lambda u: (u["promo_ordre"], u["semestre"], u["code"]))
    return liste


def calculer_bilan(ctx, etudiant_id, promotion_id):
    """Règles :
    - une UE est VALIDÉE si la meilleure note obtenue (toutes sessions et
      années confondues) >= note de validation (paramètre) ;
    - une UE évaluée sous ce seuil est NON VALIDÉE ;
    - une UE d'une promotion antérieure jamais évaluée est NON VALIDÉE
      (« non évaluée ») ;
    - une UE de la promotion actuelle sans note est EN ATTENTE
      (ni capitalisée ni comptée comme échec)."""
    seuil = ctx["params"]["note_validation"]
    validees, non_validees, en_attente = [], [], []
    prevus = cap = nc = evalues = dettes = 0
    for u in ue_du_cursus(ctx, promotion_id):
        cr = u["credits"]
        prevus += cr
        note = ctx["notes"].get((etudiant_id, u["id"]))
        u["note"] = note
        if note is not None:
            evalues += cr
            if note >= seuil:
                u["statut"] = "Validée"
                cap += cr
                validees.append(u)
            else:
                u["statut"] = "Non validée"
                nc += cr
                non_validees.append(u)
                if u["anterieure"]:
                    dettes += cr
        elif u["anterieure"]:
            u["statut"] = "Non évaluée"
            nc += cr
            dettes += cr
            non_validees.append(u)
        else:
            u["statut"] = "En attente"
            en_attente.append(u)
    return {
        "credits_prevus": prevus,
        "credits_capitalises": cap,
        "credits_non_capitalises": nc,
        "credits_en_attente": prevus - cap - nc,
        "credits_restants": prevus - cap,
        "credits_evalues": evalues,
        "dettes": dettes,
        "progression": (cap * 100.0 / prevus) if prevus else 0.0,
        "taux_reussite": (cap * 100.0 / evalues) if evalues else None,
        "nb_ue_non_validees": len(non_validees),
        "ue_validees": validees,
        "ue_non_validees": non_validees,
        "ue_en_attente": en_attente,
    }


def evaluer_risque(b, p):
    """Retourne (niveau 0..3, liste des raisons)."""
    niveau = 0
    raisons = []

    def palier(valeur, modere, eleve, libelle):
        nonlocal niveau
        if valeur >= eleve:
            niveau = max(niveau, 3)
            raisons.append("%s : %s (seuil élevé : %s)" % (libelle, fmt(valeur), fmt(eleve)))
        elif valeur >= modere:
            niveau = max(niveau, 2)
            raisons.append("%s : %s (seuil modéré : %s)" % (libelle, fmt(valeur), fmt(modere)))

    palier(b["credits_non_capitalises"], p["credits_nc_modere"], p["credits_nc_eleve"],
           "Crédits non capitalisés")
    palier(b["nb_ue_non_validees"], p["ue_nv_modere"], p["ue_nv_eleve"],
           "UE non validées")
    palier(b["dettes"], p["dettes_modere"], p["dettes_eleve"],
           "Retard : crédits non capitalisés des années antérieures")
    t = b["taux_reussite"]
    if t is not None:
        if t < p["taux_eleve"]:
            niveau = max(niveau, 3)
            raisons.append("Taux de réussite de %s %% (sous %s %%) : conditions de progression "
                           "probablement non remplies" % (fmt(round(t, 1)), fmt(p["taux_eleve"])))
        elif t < p["taux_modere"]:
            niveau = max(niveau, 2)
            raisons.append("Taux de réussite de %s %% (sous %s %%) : progression menacée"
                           % (fmt(round(t, 1)), fmt(p["taux_modere"])))
    if niveau == 0 and b["credits_non_capitalises"] > 0:
        niveau = 1
        raisons.append("%s crédit(s) non capitalisé(s) dans %d UE, sous les seuils d'alerte"
                       % (fmt(b["credits_non_capitalises"]), b["nb_ue_non_validees"]))
    if niveau == 0:
        raisons.append("Aucune situation à risque détectée avec les seuils actuels.")
    return niveau, raisons


def bilans_etudiants(conn, faculte_id=None, promotion_id=None, annee_id=None,
                     recherche="", archives=False):
    ctx = charger_contexte(conn)
    sortie = []
    for e in lister_etudiants(conn, recherche, faculte_id, promotion_id, annee_id, archives):
        b = calculer_bilan(ctx, e["id"], e["promotion_id"])
        niveau, raisons = evaluer_risque(b, ctx["params"])
        sortie.append({"etudiant": e, "bilan": b, "niveau": niveau, "raisons": raisons})
    return sortie


def statistiques(conn, faculte_id=None, promotion_id=None, annee_id=None):
    items = bilans_etudiants(conn, faculte_id, promotion_id, annee_id)
    st = {"total": len(items), "niveaux": {0: 0, 1: 0, 2: 0, 3: 0},
          "cap": 0, "nc": 0, "par_faculte": {}, "par_promotion": {}, "par_annee": {}}
    for it in items:
        e, b, n = it["etudiant"], it["bilan"], it["niveau"]
        st["niveaux"][n] += 1
        st["cap"] += b["credits_capitalises"]
        st["nc"] += b["credits_non_capitalises"]
        for cle, nom in (("par_faculte", e["faculte"]),
                         ("par_promotion", "%s %s" % (e["promotion"], e["departement"])),
                         ("par_annee", e["annee"])):
            g = st[cle].setdefault(nom, [0, 0])
            g[0] += 1
            if n >= 2:
                g[1] += 1
    return st


# ------------------------------------------------------------------
#  Sauvegarde / restauration
# ------------------------------------------------------------------
TABLES_REQUISES = {"facultes", "departements", "promotions", "annees", "ue",
                   "etudiants", "resultats", "utilisateurs", "parametres", "journal"}


def sauvegarder(conn, auteur):
    os.makedirs(SAUVEGARDE_DIR, exist_ok=True)
    nom = "uoc_sauvegarde_%s.db" % datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    chemin = os.path.join(SAUVEGARDE_DIR, nom)
    dest = sqlite3.connect(chemin)
    conn.backup(dest)
    dest.close()
    journaliser(conn, auteur, "Sauvegarde créée", nom)
    return chemin


def lister_sauvegardes():
    if not os.path.isdir(SAUVEGARDE_DIR):
        return []
    f = [os.path.join(SAUVEGARDE_DIR, n) for n in os.listdir(SAUVEGARDE_DIR) if n.endswith(".db")]
    return sorted(f, reverse=True)


def verifier_sauvegarde(fichier):
    try:
        c = sqlite3.connect(fichier)
        tables = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        ok = c.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        c.close()
    except sqlite3.Error:
        return False
    return ok and TABLES_REQUISES.issubset(tables)


def restaurer(fichier, chemin_db=None):
    """La connexion principale doit être FERMÉE avant l'appel."""
    if not verifier_sauvegarde(fichier):
        raise ErreurValidation("Fichier de sauvegarde invalide ou endommagé.")
    src = sqlite3.connect(fichier)
    dest = sqlite3.connect(chemin_db or DB_PATH)
    src.backup(dest)
    src.close()
    dest.close()


def supprimer_donnees_demo(conn, auteur):
    n = conn.execute("SELECT COUNT(*) FROM etudiants WHERE demo=1").fetchone()[0]
    conn.execute("DELETE FROM etudiants WHERE demo=1")
    conn.commit()
    journaliser(conn, auteur, "Données de démonstration supprimées", "%d étudiants" % n)
    return n


# ------------------------------------------------------------------
#  Données de démonstration (100 % fictives)
# ------------------------------------------------------------------
DEMO_FACULTES = [
    ("Sciences Informatiques", "Informatique de gestion", "INF",
     ["Algorithmique", "Programmation", "Bases de données", "Mathématiques",
      "Systèmes d'exploitation", "Réseaux", "Anglais technique", "Méthodologie"]),
    ("Théologie", "Théologie orthodoxe", "THE",
     ["Exégèse biblique", "Patristique", "Dogmatique", "Histoire de l'Église",
      "Liturgie", "Grec biblique", "Philosophie", "Méthodologie"]),
    ("Sciences Économiques et de Gestion", "Gestion financière", "ECO",
     ["Microéconomie", "Macroéconomie", "Comptabilité", "Statistique",
      "Droit des affaires", "Mathématiques financières", "Informatique", "Méthodologie"]),
]
DEMO_NOMS = ["KABONGO", "MUKENDI", "TSHIMANGA", "KALONJI", "MBUYI", "NGALULA",
             "KANKU", "MULUMBA", "BUKASA", "NTUMBA", "KAZADI", "ILUNGA"]
DEMO_PRENOMS_M = ["Jean", "Patrick", "Joseph", "Daniel", "Emmanuel", "Paul", "David", "Samuel"]
DEMO_PRENOMS_F = ["Marie", "Grâce", "Esther", "Ruth", "Sarah", "Deborah", "Rebecca", "Anne"]


def generer_donnees_demo(conn, graine=2026):
    rng = random.Random(graine)
    annees = ["2023-2024", "2024-2025", "2025-2026"]
    annee_ids = []
    for i, lib in enumerate(annees):
        cur = conn.execute("INSERT INTO annees(libelle, en_cours) VALUES (?,?)",
                           (lib, 1 if i == len(annees) - 1 else 0))
        annee_ids.append(cur.lastrowid)
    credits_sem = [8, 7, 8, 7]
    promos_par_fac = {}
    fac_ids = []
    for fac, dept, prefixe, matieres in DEMO_FACULTES:
        fid = conn.execute("INSERT INTO facultes(nom) VALUES (?)", (fac,)).lastrowid
        fac_ids.append(fid)
        did = conn.execute("INSERT INTO departements(faculte_id, nom) VALUES (?,?)",
                           (fid, dept)).lastrowid
        promos_par_fac[fid] = []
        for ordre in (1, 2, 3):
            pid = conn.execute("INSERT INTO promotions(departement_id, nom, ordre) "
                               "VALUES (?,?,?)", (did, "L%d" % ordre, ordre)).lastrowid
            promos_par_fac[fid].append(pid)
            for idx, matiere in enumerate(matieres):
                sem = 1 if idx < 4 else 2
                conn.execute("INSERT INTO ue(code, intitule, credits, promotion_id, semestre) "
                             "VALUES (?,?,?,?,?)",
                             ("%s%d%02d" % (prefixe, ordre, idx + 1),
                              "%s %s" % (matiere, "I" * ordre), credits_sem[idx % 4], pid, sem))
    ue_par_promo = {}
    for r in conn.execute("SELECT id, promotion_id, semestre FROM ue"):
        ue_par_promo.setdefault(r[1], []).append((r[0], r[2]))
    profils = [15.0, 13.5, 12.5, 11.5, 10.5, 8.5]
    n = 0
    for fid in fac_ids:
        for ordre, pid in enumerate(promos_par_fac[fid], start=1):
            for _ in range(5):
                n += 1
                sexe = rng.choice("MF")
                prenom = rng.choice(DEMO_PRENOMS_M if sexe == "M" else DEMO_PRENOMS_F)
                debut = 2025 - (ordre - 1)
                eid = conn.execute(
                    "INSERT INTO etudiants(matricule, nom, postnom, prenom, sexe, promotion_id, "
                    "annee_id, date_inscription, demo) VALUES (?,?,?,?,?,?,?,?,1)",
                    ("DEMO-%03d" % n, rng.choice(DEMO_NOMS), rng.choice(DEMO_NOMS), prenom,
                     sexe, pid, annee_ids[-1], "%d-10-%02d" % (debut, rng.randint(1, 28)))).lastrowid
                mu = rng.choice(profils)
                for o in range(1, ordre + 1):
                    p_o = promos_par_fac[fid][o - 1]
                    a_id = annee_ids[len(annee_ids) - 1 - (ordre - o)]
                    courante = (o == ordre)
                    for ue_id, sem in ue_par_promo[p_o]:
                        if courante and sem == 2:
                            continue  # semestre 2 de l'année en cours : pas encore évalué
                        note = round(max(0.0, min(20.0, rng.gauss(mu, 2.5))) * 2) / 2
                        conn.execute("INSERT INTO resultats(etudiant_id, ue_id, annee_id, session, "
                                     "note, date_saisie, saisi_par) VALUES (?,?,?,1,?,?,'demo')",
                                     (eid, ue_id, a_id, note, maintenant()))
                        if note < 10 and not courante and rng.random() < 0.5:
                            note2 = round(max(0.0, min(20.0, rng.gauss(mu + 1, 2.5))) * 2) / 2
                            conn.execute("INSERT INTO resultats(etudiant_id, ue_id, annee_id, "
                                         "session, note, date_saisie, saisi_par) "
                                         "VALUES (?,?,?,2,?,?,'demo')",
                                         (eid, ue_id, a_id, note2, maintenant()))
    conn.commit()
    comptes = [("admin", "Administrateur (démo)", "admin", "Admin@2026", None),
               ("secretaire", "Secrétaire académique (démo)", "secretaire", "Secret@2026", None),
               ("doyen.info", "Responsable Informatique (démo)", "resp_faculte", "Doyen@2026", fac_ids[0]),
               ("agent", "Agent académique (démo)", "agent", "Agent@2026", None)]
    for login, nom, role, mdp, fid in comptes:
        creer_utilisateur(conn, login, nom, role, mdp, faculte_id=fid,
                          doit_changer=0, demo=1)
    journaliser(conn, "systeme", "Données de démonstration créées", "%d étudiants fictifs" % n)


COMPTES_DEMO = ("Comptes de démonstration :\n"
                "admin / Admin@2026   -   secretaire / Secret@2026\n"
                "doyen.info / Doyen@2026   -   agent / Agent@2026")


# ------------------------------------------------------------------
#  RAPPORTS (PDF et CSV)
# ------------------------------------------------------------------
def _sous_titre_filtres(conn, faculte_id, promotion_id, annee_id):
    morceaux = []
    if faculte_id:
        r = conn.execute("SELECT nom FROM facultes WHERE id=?", (faculte_id,)).fetchone()
        morceaux.append("Faculté : %s" % (r[0] if r else "?"))
    if promotion_id:
        r = [p for p in lister_promotions(conn) if p["id"] == promotion_id]
        morceaux.append("Promotion : %s" % (r[0]["libelle"] if r else "?"))
    if annee_id:
        r = conn.execute("SELECT libelle FROM annees WHERE id=?", (annee_id,)).fetchone()
        morceaux.append("Année : %s" % (r[0] if r else "?"))
    return " | ".join(morceaux) if morceaux else "Tous les étudiants"


def _nom_complet(e):
    return " ".join(x for x in (e["nom"], e["postnom"], e["prenom"]) if x)


def rapport_risques(conn, faculte_id=None, promotion_id=None, annee_id=None):
    items = [i for i in bilans_etudiants(conn, faculte_id, promotion_id, annee_id) if i["niveau"] > 0]
    items.sort(key=lambda i: (-i["niveau"], -i["bilan"]["credits_non_capitalises"]))
    lignes = []
    for i in items:
        e, b = i["etudiant"], i["bilan"]
        lignes.append([e["matricule"], _nom_complet(e), "%s %s" % (e["promotion"], e["departement"]),
                       NIVEAUX[i["niveau"]], fmt(b["credits_non_capitalises"]),
                       b["nb_ue_non_validees"], " ; ".join(i["raisons"])])
    return {"titre": "Liste des étudiants à risque académique",
            "sous_titre": _sous_titre_filtres(conn, faculte_id, promotion_id, annee_id),
            "resume": ["%d étudiant(s) avec au moins un signal de risque." % len(items)],
            "sections": [("Étudiants à risque",
                          ["Matricule", "Nom complet", "Promotion", "Niveau", "Cr. NC", "UE NV", "Raisons"],
                          lignes, [10, 24, 22, 14, 6, 5, 0])]}


def rapport_credits_nc(conn, faculte_id=None, promotion_id=None, annee_id=None):
    lignes = []
    total = 0
    for i in bilans_etudiants(conn, faculte_id, promotion_id, annee_id):
        e, b = i["etudiant"], i["bilan"]
        for u in b["ue_non_validees"]:
            lignes.append([e["matricule"], _nom_complet(e), u["code"], u["intitule"],
                           u["promo_nom"], u["credits"], fmt(u["note"]), u["statut"]])
            total += u["credits"]
    return {"titre": "Rapport des crédits non capitalisés",
            "sous_titre": _sous_titre_filtres(conn, faculte_id, promotion_id, annee_id),
            "resume": ["%d UE non validées, %d crédits non capitalisés au total." % (len(lignes), total)],
            "sections": [("Détail par étudiant et par UE",
                          ["Matricule", "Nom complet", "Code UE", "Intitulé", "Promo",
                           "Crédits", "Note", "Statut"],
                          lignes, [10, 22, 7, 24, 5, 7, 5, 11])]}


def rapport_suivi(conn, faculte_id=None, promotion_id=None, annee_id=None):
    lignes = []
    for i in bilans_etudiants(conn, faculte_id, promotion_id, annee_id):
        e, b = i["etudiant"], i["bilan"]
        lignes.append([e["matricule"], _nom_complet(e), "%s %s" % (e["promotion"], e["departement"]),
                       b["credits_prevus"], b["credits_capitalises"], b["credits_non_capitalises"],
                       b["credits_restants"], "%s %%" % fmt(round(b["progression"], 1)),
                       NIVEAUX[i["niveau"]]])
    return {"titre": "Suivi des crédits par étudiant",
            "sous_titre": _sous_titre_filtres(conn, faculte_id, promotion_id, annee_id),
            "resume": ["%d étudiant(s)." % len(lignes)],
            "sections": [("Synthèse",
                          ["Matricule", "Nom complet", "Promotion", "Prévus", "Capit.",
                           "Non cap.", "Restants", "Progr.", "Risque"],
                          lignes, [10, 22, 20, 6, 6, 8, 8, 7, 0])]}


def rapport_fiche(conn, etudiant_id):
    e = obtenir_etudiant(conn, etudiant_id)
    if e is None:
        raise ErreurValidation("Étudiant introuvable.")
    ctx = charger_contexte(conn)
    b = calculer_bilan(ctx, etudiant_id, e["promotion_id"])
    niveau, raisons = evaluer_risque(b, ctx["params"])
    resume = [
        "Matricule : %s%s" % (e["matricule"], "   [DONNÉES DE DÉMONSTRATION]" if e["demo"] else ""),
        "Nom complet : %s   Sexe : %s" % (_nom_complet(e), e["sexe"]),
        "Faculté : %s   Département : %s" % (e["faculte"], e["departement"]),
        "Promotion : %s   Année académique : %s   Inscription : %s"
        % (e["promotion"], e["annee"], e["date_inscription"]),
        "",
        "Crédits prévus : %d   Capitalisés : %d   Non capitalisés : %d   En attente : %d"
        % (b["credits_prevus"], b["credits_capitalises"], b["credits_non_capitalises"],
           b["credits_en_attente"]),
        "Crédits restant à obtenir : %d   Progression : %s %%"
        % (b["credits_restants"], fmt(round(b["progression"], 1))),
        "Situation : %s" % NIVEAUX[niveau],
    ] + ["  - " + r for r in raisons]
    ent = ["Code", "Intitulé", "Promo", "Sem.", "Crédits", "Note", "Statut"]
    larg = [7, 34, 5, 4, 7, 5, 12]

    def lignes(liste):
        return [[u["code"], u["intitule"], u["promo_nom"], u["semestre"], u["credits"],
                 fmt(u["note"]), u["statut"]] for u in liste]
    hist = [[h["annee"], h["code"], h["intitule"], h["session"], fmt(h["note"])]
            for h in historique(conn, etudiant_id)]
    return {"titre": "Fiche académique individuelle",
            "sous_titre": "%s - %s" % (e["matricule"], _nom_complet(e)),
            "resume": resume,
            "sections": [("UE validées", ent, lignes(b["ue_validees"]), larg),
                         ("UE non validées", ent, lignes(b["ue_non_validees"]), larg),
                         ("UE en attente d'évaluation", ent, lignes(b["ue_en_attente"]), larg),
                         ("Historique des notes", ["Année", "Code", "Intitulé", "Session", "Note"],
                          hist, [10, 7, 40, 8, 6])]}


def _nom_fichier(rapport, ext):
    import unicodedata
    t = unicodedata.normalize("NFKD", rapport["titre"].lower()).encode("ascii", "ignore").decode()
    base = "".join(c if c.isalnum() else "_" for c in t)[:40].strip("_")
    return os.path.join(EXPORT_DIR, "%s_%s.%s" % (
        base, datetime.datetime.now().strftime("%Y%m%d_%H%M%S"), ext))


def exporter_csv(rapport, chemin=None):
    os.makedirs(EXPORT_DIR, exist_ok=True)
    chemin = chemin or _nom_fichier(rapport, "csv")
    with open(chemin, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow([APP_NOM + " - " + rapport["titre"]])
        w.writerow([rapport["sous_titre"]])
        w.writerow(["Généré le " + maintenant()])
        for r in rapport["resume"]:
            w.writerow([r])
        for titre, entetes, lignes, _ in rapport["sections"]:
            w.writerow([])
            w.writerow([titre])
            w.writerow(entetes)
            for l in lignes:
                w.writerow(l)
    return chemin


def _couper(texte, largeur):
    morceaux = []
    while len(texte) > largeur:
        coupe = texte.rfind(" ", 0, largeur)
        if coupe <= 0:
            coupe = largeur
        morceaux.append(texte[:coupe])
        texte = texte[coupe:].lstrip()
    morceaux.append(texte)
    return morceaux


def _lignes_tableau(entetes, lignes, largeurs, largeur_totale=100):
    """Mise en forme à chasse fixe ; largeur 0 = reste de la ligne."""
    fixe = sum(l for l in largeurs if l) + len(largeurs) - 1
    larg = [l if l else max(10, largeur_totale - fixe) for l in largeurs]

    def cellule(v, n):
        s = str(v)
        return (s[:n - 1] + ".") if len(s) > n else s.ljust(n)
    sortie = [" ".join(cellule(h, n) for h, n in zip(entetes, larg)), "-" * min(largeur_totale, sum(larg) + len(larg) - 1)]
    for l in lignes:
        if largeurs[-1] == 0 and len(str(l[-1])) > larg[-1]:
            # dernière colonne longue (ex. raisons) : retour à la ligne
            debut = " ".join(cellule(v, n) for v, n in zip(l[:-1], larg[:-1]))
            suite = _couper(str(l[-1]), larg[-1])
            sortie.append(debut + " " + suite[0])
            for s in suite[1:]:
                sortie.append(" " * (len(debut) + 1) + s)
        else:
            sortie.append(" ".join(cellule(v, n) for v, n in zip(l, larg)))
    return sortie


def _pdf_echapper(s):
    s = s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    return s.encode("cp1252", "replace")


def exporter_pdf(rapport, chemin=None):
    """Petit générateur PDF autonome (aucune bibliothèque externe)."""
    os.makedirs(EXPORT_DIR, exist_ok=True)
    chemin = chemin or _nom_fichier(rapport, "pdf")
    lignes = []
    for r in rapport["resume"]:
        lignes += _couper(r, 100) if r else [""]
    for titre, entetes, rows, largeurs in rapport["sections"]:
        lignes += ["", "## " + titre]
        if rows:
            lignes += _lignes_tableau(entetes, rows, largeurs)
        else:
            lignes.append("(aucun élément)")
    par_page = 60
    pages = [lignes[i:i + par_page] for i in range(0, len(lignes), par_page)] or [[]]
    genere = "Généré le %s - %s %s" % (maintenant(), APP_NOM, VERSION)

    objets = {}
    objets[1] = b"<< /Type /Catalog /Pages 2 0 R >>"
    objets[3] = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>"
    objets[4] = b"<< /Type /Font /Subtype /Type1 /BaseFont /Courier /Encoding /WinAnsiEncoding >>"
    objets[5] = b"<< /Type /Font /Subtype /Type1 /BaseFont /Courier-Bold /Encoding /WinAnsiEncoding >>"
    kids = []
    num = 6
    for i, page in enumerate(pages):
        c = []
        c.append(b"0.043 0.122 0.227 rg 0 792 595 50 re f")
        c.append(b"BT /F1 15 Tf 0.79 0.64 0.15 rg 40 812 Td (" + _pdf_echapper(APP_NOM) + b") Tj ET")
        c.append(b"BT /F1 9 Tf 1 1 1 rg 40 799 Td (" +
                 _pdf_echapper("Université Orthodoxe au Congo - Campus de Kananga") + b") Tj ET")
        c.append(b"BT /F1 13 Tf 0.043 0.122 0.227 rg 40 768 Td (" + _pdf_echapper(rapport["titre"]) + b") Tj ET")
        c.append(b"BT /F4 8.5 Tf 0.2 0.2 0.2 rg 40 754 Td (" + _pdf_echapper(rapport["sous_titre"][:110]) + b") Tj ET")
        c.append(b"0.79 0.64 0.15 RG 1 w 40 746 m 555 746 l S")
        c.append(b"BT 0 0 0 rg 11 TL 40 730 Td")
        for ligne in page:
            if ligne.startswith("## "):
                c.append(b"/F5 9 Tf (" + _pdf_echapper(ligne[3:]) + b") Tj T*")
            else:
                c.append(b"/F4 8.5 Tf (" + _pdf_echapper(ligne) + b") Tj T*")
        c.append(b"ET")
        c.append(b"BT /F4 7 Tf 0.4 0.4 0.4 rg 40 25 Td (" +
                 _pdf_echapper("%s   -   Page %d/%d" % (genere, i + 1, len(pages))) + b") Tj ET")
        flux = b"\n".join(c)
        objets[num] = b"<< /Length %d >>\nstream\n" % len(flux) + flux + b"\nendstream"
        objets[num + 1] = (b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
                           b"/Resources << /Font << /F1 3 0 R /F4 4 0 R /F5 5 0 R >> >> "
                           b"/Contents %d 0 R >>" % num)
        kids.append(num + 1)
        num += 2
    objets[2] = b"<< /Type /Pages /Kids [" + b" ".join(b"%d 0 R" % k for k in kids) + \
        b"] /Count %d >>" % len(kids)
    sortie = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    positions = {}
    for n in sorted(objets):
        positions[n] = len(sortie)
        sortie += b"%d 0 obj\n" % n + objets[n] + b"\nendobj\n"
    xref = len(sortie)
    total = max(objets) + 1
    sortie += b"xref\n0 %d\n0000000000 65535 f \n" % total
    for n in range(1, total):
        sortie += b"%010d 00000 n \n" % positions[n]
    sortie += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (total, xref)
    with open(chemin, "wb") as f:
        f.write(bytes(sortie))
    return chemin



# ====================================================================
#  INTERFACE (Kivy) - fonctionne dans Pydroid 3
# ====================================================================
BLEU_NUIT = (0.043, 0.122, 0.227, 1)
BLEU_MOYEN = (0.106, 0.231, 0.400, 1)
OR = (0.788, 0.635, 0.153, 1)
BLANC = (1, 1, 1, 1)
FOND = (0.945, 0.953, 0.969, 1)
TEXTE = (0.10, 0.14, 0.22, 1)
GRIS = (0.42, 0.47, 0.55, 1)
VERT = (0.16, 0.58, 0.33, 1)
JAUNE = (0.85, 0.65, 0.05, 1)
ORANGE = (0.90, 0.45, 0.10, 1)
ROUGE = (0.80, 0.18, 0.18, 1)
COULEUR_NIVEAU = {0: VERT, 1: JAUNE, 2: ORANGE, 3: ROUGE}
HEX_NIVEAU = {0: "2a9454", 1: "d9a60d", 2: "e6731a", 3: "cc2e2e"}


def lancer_application():
    import traceback
    from kivy.app import App
    from kivy.clock import Clock
    from kivy.core.window import Window
    from kivy.graphics import Color, RoundedRectangle
    from kivy.metrics import dp, sp
    from kivy.uix.boxlayout import BoxLayout
    from kivy.uix.button import Button
    from kivy.uix.gridlayout import GridLayout
    from kivy.uix.label import Label
    from kivy.uix.popup import Popup
    from kivy.uix.screenmanager import ScreenManager, Screen, FadeTransition
    from kivy.uix.scrollview import ScrollView
    from kivy.uix.spinner import Spinner
    from kivy.uix.textinput import TextInput
    from kivy.uix.widget import Widget
    from kivy.utils import escape_markup

    try:
        Window.softinput_mode = "below_target"
    except Exception:
        pass
    Window.clearcolor = FOND

    # ---------------- Petits composants réutilisables ----------------
    class Bloc(BoxLayout):
        """BoxLayout avec fond coloré arrondi."""
        def __init__(self, couleur=BLANC, rayon=12, **kw):
            kw.setdefault("orientation", "vertical")
            super().__init__(**kw)
            with self.canvas.before:
                Color(*couleur)
                self._fond = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(rayon)])
            self.bind(pos=self._maj, size=self._maj)

        def _maj(self, *args):
            self._fond.pos = self.pos
            self._fond.size = self.size

    def carte(espacement=6):
        c = Bloc(couleur=BLANC, padding=dp(12), spacing=dp(espacement), size_hint_y=None)
        c.bind(minimum_height=c.setter("height"))
        return c

    def lbl(texte, taille=14, couleur=TEXTE, gras=False, align="left", markup=False):
        l = Label(text=str(texte), font_size=sp(taille), color=couleur, bold=gras,
                  halign=align, valign="middle", size_hint_y=None, markup=markup)
        l.bind(width=lambda w, v: setattr(w, "text_size", (v, None)))
        l.bind(texture_size=lambda w, t: setattr(w, "height", t[1] + dp(6)))
        return l

    def btn(texte, action, couleur=BLEU_NUIT, couleur_texte=BLANC, hauteur=46, taille=14,
            align="center", markup=False, **kw):
        b = Button(text=texte, font_size=sp(taille), color=couleur_texte, markup=markup,
                   background_normal="", background_color=couleur, halign=align,
                   valign="middle", size_hint_y=None, height=dp(hauteur), **kw)
        b.bind(size=lambda w, s: setattr(w, "text_size", (s[0] - dp(16), s[1])))
        b.bind(on_release=lambda *a: action())
        return b

    def champ(indice="", texte="", mdp=False, filtre=None):
        return TextInput(hint_text=indice, text="" if texte is None else str(texte),
                         password=mdp, multiline=False, input_filter=filtre,
                         size_hint_y=None, height=dp(46), font_size=sp(15),
                         padding=[dp(10), dp(12), dp(10), dp(10)], write_tab=False)

    def liste(valeurs, texte=None):
        valeurs = list(valeurs)
        return Spinner(text=texte if texte is not None else (valeurs[0] if valeurs else ""),
                       values=valeurs, size_hint_y=None, height=dp(46), font_size=sp(14),
                       background_normal="", background_color=BLEU_MOYEN, color=BLANC)

    def rangee(*widgets, hauteur=46):
        r = BoxLayout(orientation="horizontal", spacing=dp(8), size_hint_y=None, height=dp(hauteur))
        for w in widgets:
            r.add_widget(w)
        return r

    def titre_section(texte):
        return lbl(texte, 16, couleur=BLEU_NUIT, gras=True)

    def barre(ratio, couleur, hauteur=14):
        ratio = max(0.0, min(1.0, ratio))
        fond = Bloc(couleur=(0.88, 0.90, 0.93, 1), rayon=6, orientation="horizontal",
                    size_hint_y=None, height=dp(hauteur))
        if ratio > 0:
            fond.add_widget(Bloc(couleur=couleur, rayon=6, size_hint_x=ratio))
        if ratio < 1:
            fond.add_widget(Widget(size_hint_x=1 - ratio))
        return fond

    def graphique(titre, donnees):
        """donnees : liste de (libellé, valeur, maximum, couleur, texte_valeur)."""
        c = carte(8)
        c.add_widget(lbl(titre, 15, couleur=BLEU_NUIT, gras=True))
        if not donnees:
            c.add_widget(lbl("Aucune donnée", 13, couleur=GRIS))
        for libelle, valeur, maximum, couleur, texte_val in donnees:
            c.add_widget(rangee(lbl(libelle, 12), lbl(texte_val, 12, gras=True, align="right"),
                                hauteur=22))
            c.add_widget(barre(valeur / maximum if maximum else 0, couleur))
        return c

    def popup_contenu(titre, widgets, boutons, hauteur=0.75):
        boite = BoxLayout(orientation="vertical", padding=dp(8), spacing=dp(8))
        sv = ScrollView(do_scroll_x=False)
        g = GridLayout(cols=1, size_hint_y=None, spacing=dp(8))
        g.bind(minimum_height=g.setter("height"))
        for w in widgets:
            g.add_widget(w)
        sv.add_widget(g)
        boite.add_widget(sv)
        p = Popup(title=titre, content=boite, size_hint=(0.94, hauteur), auto_dismiss=False)
        r = BoxLayout(orientation="horizontal", spacing=dp(8), size_hint_y=None, height=dp(48))
        for texte, action, couleur in boutons:
            r.add_widget(btn(texte, (lambda a=action: a(p)), couleur=couleur,
                             couleur_texte=BLEU_NUIT if couleur == OR else BLANC))
        boite.add_widget(r)
        p.open()
        return p

    def message(titre, texte):
        popup_contenu(titre, [lbl(texte, 14, couleur=BLANC)],
                      [("OK", lambda p: p.dismiss(), OR)], hauteur=0.5)

    def confirmer(titre, texte, action):
        def ok(p):
            p.dismiss()
            action()
        popup_contenu(titre, [lbl(texte, 14, couleur=BLANC)],
                      [("Annuler", lambda p: p.dismiss(), BLEU_MOYEN),
                       ("Confirmer", ok, ROUGE)], hauteur=0.45)

    def executer(action, apres=None):
        """Exécute une action ; affiche les erreurs proprement."""
        try:
            r = action()
        except ErreurValidation as e:
            message("Vérifiez la saisie", str(e))
            return None
        except Exception:
            message("Erreur inattendue", traceback.format_exc()[-900:])
            return None
        if apres:
            apres(r)
        return r

    def etiquette_niveau(n):
        return "[color=#%s][b]%s[/b][/color]" % (HEX_NIVEAU[n], NIVEAUX[n])

    def nom_complet(e):
        return " ".join(x for x in (e["nom"], e["postnom"], e["prenom"]) if x)

    # ---------------- Filtres faculté / promotion / année ----------------
    class Filtres:
        def __init__(self, appli, rappel, faculte=True, promotion=True, annee=True):
            self.appli = appli
            conn = appli.conn
            imp = appli.faculte_imposee()
            facs = [f for f in lister_facultes(conn) if not imp or f["id"] == imp]
            self.map_fac = {"Toutes les facultés": None}
            self.map_fac.update({f["nom"]: f["id"] for f in facs})
            self.map_pro = {"Toutes les promotions": None}
            self.map_pro.update({p["libelle"]: p["id"] for p in lister_promotions(conn, imp)})
            self.map_ann = {"Toutes les années": None}
            self.map_ann.update({a["libelle"]: a["id"] for a in lister_annees(conn)})
            self.widgets = []
            self.s_fac = self.s_pro = self.s_ann = None
            if faculte and not imp:
                self.s_fac = liste(self.map_fac.keys())
                self.widgets.append(self.s_fac)
            if promotion:
                self.s_pro = liste(self.map_pro.keys())
                self.widgets.append(self.s_pro)
            if annee:
                self.s_ann = liste(self.map_ann.keys())
                self.widgets.append(self.s_ann)
            for s in self.widgets:
                s.bind(text=lambda *a: rappel())

        def valeurs(self):
            imp = self.appli.faculte_imposee()
            return {"faculte_id": imp or (self.map_fac.get(self.s_fac.text) if self.s_fac else None),
                    "promotion_id": self.map_pro.get(self.s_pro.text) if self.s_pro else None,
                    "annee_id": self.map_ann.get(self.s_ann.text) if self.s_ann else None}

    # ---------------- Écran de base ----------------
    class EcranBase(Screen):
        titre = ""
        retour = "tableau"
        permission = None

        def __init__(self, **kw):
            super().__init__(**kw)
            racine = BoxLayout(orientation="vertical")
            entete = Bloc(couleur=BLEU_NUIT, rayon=0, orientation="horizontal",
                          size_hint_y=None, height=dp(58), padding=[dp(8), dp(6)], spacing=dp(8))
            if self.retour:
                entete.add_widget(btn("< Retour", self.revenir, couleur=BLEU_MOYEN, hauteur=44,
                                      size_hint_x=None, width=dp(92)))
            t = Label(text=self.titre, color=OR, bold=True, font_size=sp(17),
                      halign="left", valign="middle")
            t.bind(size=lambda w, s: setattr(w, "text_size", s))
            entete.add_widget(t)
            self.ajouter_entete(entete)
            racine.add_widget(entete)
            self.defilement = ScrollView(do_scroll_x=False)
            self.contenu = GridLayout(cols=1, size_hint_y=None, spacing=dp(10), padding=dp(12))
            self.contenu.bind(minimum_height=self.contenu.setter("height"))
            self.defilement.add_widget(self.contenu)
            racine.add_widget(self.defilement)
            self.add_widget(racine)

        def ajouter_entete(self, entete):
            pass

        @property
        def appli(self):
            return App.get_running_app()

        def revenir(self):
            self.appli.aller(self.retour)

        def ajouter(self, *widgets):
            for w in widgets:
                self.contenu.add_widget(w)

        def on_pre_enter(self, *args):
            self.rafraichir()

        def rafraichir(self):
            self.contenu.clear_widgets()
            self.defilement.scroll_y = 1
            a = self.appli
            if self.permission and not a.peut(self.permission):
                self.ajouter(lbl("Accès refusé : votre rôle ne permet pas d'ouvrir cet écran.",
                                 couleur=ROUGE))
                return
            try:
                self.construire()
            except Exception:
                self.ajouter(lbl("Erreur :\n" + traceback.format_exc()[-1200:], 12, couleur=ROUGE))

        def construire(self):
            pass

    # ---------------- 1. Splash ----------------
    class EcranSplash(Screen):
        def __init__(self, **kw):
            super().__init__(**kw)
            fond = Bloc(couleur=BLEU_NUIT, rayon=0, padding=dp(30), spacing=dp(10))
            fond.add_widget(Widget())
            fond.add_widget(lbl("UOC", 54, couleur=OR, gras=True, align="center"))
            fond.add_widget(lbl("ACADEMIC TRACKER", 24, couleur=BLANC, gras=True, align="center"))
            fond.add_widget(lbl("Université Orthodoxe au Congo\nCampus de Kananga", 15,
                                couleur=(0.8, 0.85, 0.95, 1), align="center"))
            fond.add_widget(lbl("Suivi des crédits et détection des risques académiques", 13,
                                couleur=OR, align="center"))
            fond.add_widget(Widget())
            fond.add_widget(lbl("Version %s" % VERSION, 11, couleur=(0.7, 0.75, 0.85, 1), align="center"))
            self.add_widget(fond)

        def on_enter(self, *args):
            Clock.schedule_once(lambda dt: App.get_running_app().aller("connexion"), 2)

    # ---------------- 2. Connexion ----------------
    class EcranConnexion(EcranBase):
        titre = "Connexion"
        retour = None

        def construire(self):
            a = self.appli
            self.ajouter(Widget(size_hint_y=None, height=dp(20)),
                         lbl("UOC ACADEMIC TRACKER", 22, couleur=BLEU_NUIT, gras=True, align="center"),
                         lbl("Identifiez-vous pour continuer", 14, couleur=GRIS, align="center"))
            c = carte(10)
            self.c_login = champ("Identifiant")
            self.c_mdp = champ("Mot de passe", mdp=True)
            c.add_widget(self.c_login)
            c.add_widget(self.c_mdp)
            c.add_widget(btn("Se connecter", self.connecter, couleur=OR, couleur_texte=BLEU_NUIT))
            self.ajouter(c)
            if a.conn.execute("SELECT COUNT(*) FROM utilisateurs WHERE demo=1 AND actif=1").fetchone()[0]:
                info = carte()
                info.add_widget(lbl(COMPTES_DEMO, 12, couleur=GRIS))
                info.add_widget(lbl("Données de démonstration fictives. Désactivez ces comptes "
                                    "avant toute utilisation réelle.", 11, couleur=ORANGE))
                self.ajouter(info)

        def connecter(self):
            a = self.appli
            import time
            if time.time() < a.bloque_jusqua:
                message("Patientez", "Trop de tentatives. Réessayez dans %d secondes."
                        % int(a.bloque_jusqua - time.time() + 1))
                return
            u = authentifier(a.conn, self.c_login.text, self.c_mdp.text)
            if u is None:
                a.echecs += 1
                journaliser(a.conn, self.c_login.text.strip().lower(), "Échec de connexion")
                if a.echecs >= 5:
                    a.bloque_jusqua = time.time() + 30
                    a.echecs = 0
                message("Connexion refusée", "Identifiant ou mot de passe incorrect, "
                        "ou compte désactivé.")
                return
            a.echecs = 0
            a.utilisateur = u
            journaliser(a.conn, u["login"], "Connexion")
            self.c_mdp.text = ""
            a.aller("tableau")
            if u["doit_changer"]:
                popup_changer_mdp(obligatoire=True)

    def popup_changer_mdp(obligatoire=False):
        a = App.get_running_app()
        ancien = champ("Mot de passe actuel", mdp=True)
        n1 = champ("Nouveau mot de passe", mdp=True)
        n2 = champ("Confirmer le nouveau mot de passe", mdp=True)
        widgets = []
        if obligatoire:
            widgets.append(lbl("Vous devez changer votre mot de passe avant de continuer.",
                               13, couleur=OR))
        widgets += [ancien, n1, n2,
                    lbl("8 caractères minimum, avec des lettres et des chiffres.", 12,
                        couleur=(0.8, 0.85, 0.95, 1))]

        def valider(p):
            u = a.utilisateur
            r = a.conn.execute("SELECT * FROM utilisateurs WHERE id=?", (u["id"],)).fetchone()
            if not verifier_mdp(ancien.text, r["sel"], r["hash"]):
                message("Erreur", "Mot de passe actuel incorrect.")
                return
            if n1.text != n2.text:
                message("Erreur", "Les deux nouveaux mots de passe sont différents.")
                return
            if n1.text == ancien.text:
                message("Erreur", "Choisissez un mot de passe différent de l'ancien.")
                return
            if executer(lambda: changer_mdp(a.conn, u["id"], n1.text, u["login"]) or True) is None:
                return
            u["doit_changer"] = 0
            p.dismiss()
            message("Succès", "Mot de passe modifié.")

        boutons = [("Valider", valider, OR)]
        if obligatoire:
            boutons.insert(0, ("Déconnexion", lambda p: (p.dismiss(), a.deconnecter()), BLEU_MOYEN))
        else:
            boutons.insert(0, ("Annuler", lambda p: p.dismiss(), BLEU_MOYEN))
        popup_contenu("Changer le mot de passe", widgets, boutons, hauteur=0.7)

    # ---------------- 3. Tableau de bord ----------------
    MODULES = [
        ("Étudiants", "etudiants", "etudiants_lire"),
        ("Suivi des crédits", "credits", "etudiants_lire"),
        ("Alertes académiques", "alertes", "alertes"),
        ("Rapports", "rapports", "rapports"),
        ("Unités d'enseignement", "ue", "ue_gerer"),
        ("Structure académique", "structure", "ue_gerer"),
        ("Utilisateurs", "utilisateurs", "utilisateurs"),
        ("Paramètres", "parametres", None),
    ]

    class EcranTableau(EcranBase):
        titre = "Tableau de bord"
        retour = None

        def ajouter_entete(self, entete):
            entete.add_widget(btn("Quitter", lambda: self.appli.deconnecter(), couleur=BLEU_MOYEN,
                                  hauteur=44, size_hint_x=None, width=dp(90)))

        def construire(self):
            a = self.appli
            u = a.utilisateur
            if u is None:
                return
            portee = ""
            if a.faculte_imposee():
                r = a.conn.execute("SELECT nom FROM facultes WHERE id=?", (a.faculte_imposee(),)).fetchone()
                portee = " - " + (r[0] if r else "")
            self.ajouter(lbl("Bonjour, %s" % u["nom"], 18, gras=True),
                         lbl(ROLES[u["role"]] + portee, 13, couleur=GRIS))
            st = statistiques(a.conn, faculte_id=a.faculte_imposee())
            grille = GridLayout(cols=2, spacing=dp(8), size_hint_y=None)
            grille.bind(minimum_height=grille.setter("height"))
            tuiles = [("Étudiants", st["total"], BLEU_NUIT),
                      ("Sans risque détecté", st["niveaux"][0], VERT),
                      ("Risque modéré", st["niveaux"][2], ORANGE),
                      ("Risque élevé", st["niveaux"][3], ROUGE),
                      ("Crédits capitalisés", st["cap"], BLEU_MOYEN),
                      ("Crédits non capitalisés", st["nc"], OR)]
            for titre, valeur, couleur in tuiles:
                t = Bloc(couleur=BLANC, padding=dp(10), size_hint_y=None, height=dp(84))
                t.add_widget(lbl(str(valeur), 24, couleur=couleur, gras=True))
                t.add_widget(lbl(titre, 12, couleur=GRIS))
                grille.add_widget(t)
            self.ajouter(grille)
            if st["niveaux"][1]:
                self.ajouter(lbl("+ %d étudiant(s) à risque faible." % st["niveaux"][1], 12, couleur=GRIS))

            self.ajouter(titre_section("Modules"))
            menu = GridLayout(cols=2, spacing=dp(8), size_hint_y=None)
            menu.bind(minimum_height=menu.setter("height"))
            for texte, ecran, perm in MODULES:
                if perm is None or a.peut(perm):
                    menu.add_widget(btn(texte, (lambda e=ecran: a.aller(e)), hauteur=58))
            self.ajouter(menu)

            self.ajouter(titre_section("Statistiques"))
            total = max(st["total"], 1)
            self.ajouter(graphique("Répartition des risques", [
                (NIVEAUX[n], st["niveaux"][n], total, COULEUR_NIVEAU[n], str(st["niveaux"][n]))
                for n in (0, 1, 2, 3)]))
            for titre, cle in (("Étudiants à risque modéré ou élevé par faculté", "par_faculte"),
                               ("... par promotion", "par_promotion"),
                               ("... par année académique", "par_annee")):
                self.ajouter(graphique(titre, [
                    (nom, v[1], v[0], ORANGE, "%d / %d" % (v[1], v[0]))
                    for nom, v in sorted(st[cle].items())]))

    # ---------------- 4. Liste des étudiants ----------------
    class EcranEtudiants(EcranBase):
        titre = "Étudiants"
        permission = "etudiants_lire"

        def construire(self):
            a = self.appli
            self._ev = None
            if a.peut("etudiants_ecrire"):
                self.ajouter(btn("+ Ajouter un étudiant", self.nouveau, couleur=OR, couleur_texte=BLEU_NUIT))
            self.recherche = champ("Rechercher : matricule, nom, postnom, prénom")
            self.recherche.bind(text=lambda *x: self.planifier())
            self.filtres = Filtres(a, self.afficher, annee=False)
            self.etat = liste(["Dossiers actifs", "Dossiers archivés"])
            self.etat.bind(text=lambda *x: self.afficher())
            self.ajouter(self.recherche, *self.filtres.widgets)
            self.ajouter(self.etat)
            self.compte = lbl("", 12, couleur=GRIS)
            self.zone = GridLayout(cols=1, spacing=dp(6), size_hint_y=None)
            self.zone.bind(minimum_height=self.zone.setter("height"))
            self.ajouter(self.compte, self.zone)
            self.afficher()

        def nouveau(self):
            self.appli.contexte["etudiant_id"] = None
            self.appli.aller("form_etudiant")

        def planifier(self):
            if self._ev:
                self._ev.cancel()
            self._ev = Clock.schedule_once(lambda dt: self.afficher(), 0.35)

        def afficher(self):
            a = self.appli
            f = self.filtres.valeurs()
            items = bilans_etudiants(a.conn, f["faculte_id"], f["promotion_id"], None,
                                     self.recherche.text, self.etat.text == "Dossiers archivés")
            self.zone.clear_widgets()
            self.compte.text = "%d dossier(s)%s" % (len(items), " (200 premiers affichés)" if len(items) > 200 else "")
            for it in items[:200]:
                e = it["etudiant"]
                texte = "[b]%s[/b]%s\n%s\n%s %s  -  %s" % (
                    escape_markup(e["matricule"]), "  [color=#e6731a][DÉMO][/color]" if e["demo"] else "",
                    escape_markup(nom_complet(e)), escape_markup(e["promotion"]),
                    escape_markup(e["departement"]), etiquette_niveau(it["niveau"]))
                self.zone.add_widget(btn(texte, (lambda i=e["id"]: self.ouvrir(i)), couleur=BLANC,
                                         couleur_texte=TEXTE, hauteur=82, align="left", markup=True))

        def ouvrir(self, eid):
            self.appli.contexte["etudiant_id"] = eid
            self.appli.aller("profil")

    # ---------------- 5. Ajouter / modifier un étudiant ----------------
    class EcranFormEtudiant(EcranBase):
        titre = "Dossier étudiant"
        retour = "etudiants"
        permission = "etudiants_ecrire"

        def construire(self):
            a = self.appli
            eid = a.contexte.get("etudiant_id")
            e = obtenir_etudiant(a.conn, eid) if eid else None
            promos = lister_promotions(a.conn, a.faculte_imposee())
            annees = lister_annees(a.conn)
            if not promos or not annees:
                self.ajouter(lbl("Créez d'abord au moins une promotion et une année académique "
                                 "(écran Structure académique).", couleur=ROUGE))
                return
            self.map_pro = {p["libelle"]: p["id"] for p in promos}
            self.map_ann = {x["libelle"]: x["id"] for x in annees}
            ec = annee_en_cours(a.conn)
            self.ajouter(titre_section("Modifier le dossier" if e else "Nouvel étudiant"))
            self.c = {
                "matricule": champ("Matricule *", e and e["matricule"]),
                "nom": champ("Nom *", e and e["nom"]),
                "postnom": champ("Postnom", e and e["postnom"]),
                "prenom": champ("Prénom *", e and e["prenom"]),
                "date_inscription": champ("Date d'inscription (AAAA-MM-JJ) *",
                                          e["date_inscription"] if e else datetime.date.today().isoformat()),
            }
            self.s_sexe = liste(["M", "F"], e["sexe"] if e else "Sexe *")
            lib_pro = [p["libelle"] for p in promos if e and p["id"] == e["promotion_id"]]
            self.s_pro = liste(self.map_pro.keys(), lib_pro[0] if lib_pro else "Promotion *")
            self.s_ann = liste(self.map_ann.keys(), e["annee"] if e else (ec["libelle"] if ec else "Année *"))
            for cle in ("matricule", "nom", "postnom", "prenom"):
                self.ajouter(self.c[cle])
            self.ajouter(lbl("Sexe", 12, couleur=GRIS), self.s_sexe,
                         lbl("Promotion (faculté et département en découlent)", 12, couleur=GRIS), self.s_pro,
                         lbl("Année académique", 12, couleur=GRIS), self.s_ann,
                         self.c["date_inscription"],
                         btn("Enregistrer", self.enregistrer, couleur=OR, couleur_texte=BLEU_NUIT))

        def enregistrer(self):
            a = self.appli
            d = {k: w.text for k, w in self.c.items()}
            d["sexe"] = self.s_sexe.text if self.s_sexe.text in ("M", "F") else ""
            d["promotion_id"] = self.map_pro.get(self.s_pro.text)
            d["annee_id"] = self.map_ann.get(self.s_ann.text)

            def fini(eid):
                a.contexte["etudiant_id"] = eid
                a.aller("profil")
            executer(lambda: enregistrer_etudiant(a.conn, d, a.utilisateur["login"],
                                                  a.contexte.get("etudiant_id")), fini)

    # ---------------- 6. Profil académique ----------------
    class EcranProfil(EcranBase):
        titre = "Profil académique"
        retour = "etudiants"
        permission = "etudiants_lire"

        def construire(self):
            a = self.appli
            eid = a.contexte.get("etudiant_id")
            e = obtenir_etudiant(a.conn, eid) if eid else None
            if e is None:
                self.ajouter(lbl("Étudiant introuvable.", couleur=ROUGE))
                return
            if a.faculte_imposee() and e["faculte_id"] != a.faculte_imposee():
                self.ajouter(lbl("Cet étudiant n'appartient pas à votre faculté.", couleur=ROUGE))
                return
            ctx = charger_contexte(a.conn)
            b = calculer_bilan(ctx, eid, e["promotion_id"])
            niveau, raisons = evaluer_risque(b, ctx["params"])
            self.etudiant = e

            c = carte()
            c.add_widget(lbl(nom_complet(e), 18, couleur=BLEU_NUIT, gras=True))
            if e["demo"]:
                c.add_widget(lbl("DONNÉES DE DÉMONSTRATION (fictives)", 11, couleur=ORANGE, gras=True))
            if e["archive"]:
                c.add_widget(lbl("DOSSIER ARCHIVÉ", 12, couleur=ROUGE, gras=True))
            for t in ("Matricule : %s   -   Sexe : %s" % (e["matricule"], e["sexe"]),
                      "Faculté : %s" % e["faculte"], "Département : %s" % e["departement"],
                      "Promotion : %s   -   Année : %s" % (e["promotion"], e["annee"]),
                      "Inscrit le : %s" % e["date_inscription"]):
                c.add_widget(lbl(t, 13))
            self.ajouter(c)

            c = carte(4)
            c.add_widget(titre_section("Suivi des crédits"))
            for texte, val, coul in (("Crédits prévus", b["credits_prevus"], TEXTE),
                                     ("Crédits capitalisés", b["credits_capitalises"], VERT),
                                     ("Crédits non capitalisés", b["credits_non_capitalises"], ROUGE),
                                     ("Crédits en attente d'évaluation", b["credits_en_attente"], GRIS),
                                     ("Crédits restant à obtenir", b["credits_restants"], BLEU_MOYEN)):
                c.add_widget(rangee(lbl(texte, 13), lbl(str(val), 14, couleur=coul, gras=True, align="right"),
                                    hauteur=26))
            c.add_widget(lbl("Progression : %s %%" % fmt(round(b["progression"], 1)), 13, gras=True))
            c.add_widget(barre(b["progression"] / 100.0, OR))
            if b["taux_reussite"] is not None:
                c.add_widget(lbl("Taux de réussite sur les UE évaluées : %s %%"
                                 % fmt(round(b["taux_reussite"], 1)), 12, couleur=GRIS))
            self.ajouter(c)

            c = carte()
            c.add_widget(lbl(etiquette_niveau(niveau), 16, markup=True))
            for r in raisons:
                c.add_widget(lbl("- " + r, 13))
            self.ajouter(c)

            actions = GridLayout(cols=2, spacing=dp(8), size_hint_y=None)
            actions.bind(minimum_height=actions.setter("height"))
            if a.peut("resultats_saisir"):
                actions.add_widget(btn("Saisir une note", self.saisir_note, couleur=OR, couleur_texte=BLEU_NUIT))
            if a.peut("etudiants_ecrire"):
                actions.add_widget(btn("Modifier", lambda: a.aller("form_etudiant")))
                actions.add_widget(btn("Désarchiver" if e["archive"] else "Archiver", self.archiver))
            if a.peut("etudiants_supprimer"):
                actions.add_widget(btn("Supprimer", self.supprimer, couleur=ROUGE))
            if a.peut("rapports"):
                actions.add_widget(btn("Fiche PDF", lambda: self.exporter("pdf"), couleur=BLEU_MOYEN))
                actions.add_widget(btn("Fiche CSV", lambda: self.exporter("csv"), couleur=BLEU_MOYEN))
            self.ajouter(actions)

            for titre, cle, coul in (("UE non validées", "ue_non_validees", ROUGE),
                                     ("UE validées", "ue_validees", VERT),
                                     ("UE en attente d'évaluation", "ue_en_attente", GRIS)):
                c = carte(4)
                c.add_widget(lbl("%s (%d)" % (titre, len(b[cle])), 15, couleur=coul, gras=True))
                if not b[cle]:
                    c.add_widget(lbl("Aucune", 12, couleur=GRIS))
                for u in b[cle]:
                    c.add_widget(lbl("%s - %s  |  %s S%s  |  %d cr.  |  note : %s"
                                     % (u["code"], u["intitule"], u["promo_nom"], u["semestre"],
                                        u["credits"], fmt(u["note"])), 12))
                self.ajouter(c)

            c = carte(4)
            c.add_widget(titre_section("Historique académique"))
            hist = historique(a.conn, eid)
            if not hist:
                c.add_widget(lbl("Aucune note enregistrée.", 12, couleur=GRIS))
            for h in hist:
                texte = "%s  |  %s %s  |  session %d  |  [b]%s[/b]" % (
                    h["annee"], h["code"], escape_markup(h["intitule"]), h["session"], fmt(h["note"]))
                if a.peut("resultats_saisir"):
                    c.add_widget(btn(texte, (lambda r=h: self.action_note(r)), couleur=(0.96, 0.97, 0.99, 1),
                                     couleur_texte=TEXTE, hauteur=44, taille=12, align="left", markup=True))
                else:
                    c.add_widget(lbl(texte, 12, markup=True))
            self.ajouter(c)

        def saisir_note(self, defaut=None):
            a = self.appli
            e = self.etudiant
            ues = ue_du_cursus(charger_contexte(a.conn), e["promotion_id"])
            if not ues:
                message("Aucune UE", "Aucune UE n'est définie pour ce parcours.")
                return
            map_ue = {"%s - %s (%s S%s, %d cr.)" % (u["code"], u["intitule"], u["promo_nom"],
                                                     u["semestre"], u["credits"]): u["id"] for u in ues}
            map_ann = {x["libelle"]: x["id"] for x in lister_annees(a.conn)}
            ec = annee_en_cours(a.conn)
            s_ue = liste(map_ue.keys(), "Choisir l'UE")
            s_ann = liste(map_ann.keys(), ec["libelle"] if ec else "Année")
            s_ses = liste(["Session 1", "Session 2"])
            note = champ("Note sur %s" % fmt(lire_parametres(a.conn)["note_maximale"]), filtre="float")
            if defaut:
                for k, v in map_ue.items():
                    if v == defaut["ue_id"]:
                        s_ue.text = k
                s_ann.text = defaut["annee"]
                s_ses.text = "Session %d" % defaut["session"]
                note.text = fmt(defaut["note"])

            def valider(p):
                if s_ue.text not in map_ue or s_ann.text not in map_ann:
                    message("Vérifiez la saisie", "Choisissez l'UE et l'année.")
                    return

                def fini(_):
                    p.dismiss()
                    self.rafraichir()
                executer(lambda: enregistrer_resultat(a.conn, e["id"], map_ue[s_ue.text],
                                                      map_ann[s_ann.text], int(s_ses.text[-1]),
                                                      note.text, a.utilisateur["login"]) or True, fini)
            popup_contenu("Saisie d'une note - " + e["matricule"],
                          [lbl("UE", 12, couleur=BLANC), s_ue, lbl("Année académique", 12, couleur=BLANC),
                           s_ann, s_ses, note,
                           lbl("Une nouvelle saisie pour la même UE, année et session remplace "
                               "l'ancienne note.", 11, couleur=(0.8, 0.85, 0.95, 1))],
                          [("Annuler", lambda p: p.dismiss(), BLEU_MOYEN), ("Enregistrer", valider, OR)])

        def action_note(self, h):
            a = self.appli

            def modifier(p):
                p.dismiss()
                self.saisir_note(defaut=h)

            def supprimer(p):
                p.dismiss()
                confirmer("Supprimer la note", "Supprimer la note %s de %s ?" % (fmt(h["note"]), h["code"]),
                          lambda: executer(lambda: supprimer_resultat(a.conn, h["id"], a.utilisateur["login"])
                                           or True, lambda _: self.rafraichir()))
            popup_contenu("Note %s - %s" % (h["code"], h["annee"]),
                          [lbl("Session %d : %s" % (h["session"], fmt(h["note"])), 14, couleur=BLANC)],
                          [("Fermer", lambda p: p.dismiss(), BLEU_MOYEN), ("Modifier", modifier, OR),
                           ("Supprimer", supprimer, ROUGE)], hauteur=0.4)

        def archiver(self):
            a = self.appli
            e = self.etudiant
            executer(lambda: archiver_etudiant(a.conn, e["id"], not e["archive"], a.utilisateur["login"]) or True,
                     lambda _: self.rafraichir())

        def supprimer(self):
            a = self.appli
            e = self.etudiant
            confirmer("Supprimer le dossier",
                      "Supprimer définitivement le dossier %s et toutes ses notes ?\n"
                      "Préférez l'archivage pour garder l'historique." % e["matricule"],
                      lambda: executer(lambda: supprimer_etudiant(a.conn, e["id"], a.utilisateur["login"]) or True,
                                       lambda _: a.aller("etudiants")))

        def exporter(self, fmt_):
            a = self.appli
            executer(lambda: exporter_rapport(rapport_fiche(a.conn, self.etudiant["id"]), fmt_),
                     lambda chemin: message("Fiche exportée", chemin))

    def exporter_rapport(rapport, fmt_):
        return exporter_pdf(rapport) if fmt_ == "pdf" else exporter_csv(rapport)

    # ---------------- 7. Gestion des UE ----------------
    class EcranUE(EcranBase):
        titre = "Unités d'enseignement"
        permission = "ue_gerer"

        def construire(self):
            a = self.appli
            promos = lister_promotions(a.conn, a.faculte_imposee())
            self.map_pro = {p["libelle"]: p["id"] for p in promos}
            self.map_sem = {s["libelle"]: s["numero"] for s in lister_semestres(a.conn)}
            c = carte(8)
            c.add_widget(titre_section("Nouvelle UE"))
            self.c_code = champ("Code (ex. INF101) *")
            self.c_int = champ("Intitulé *")
            self.c_cr = champ("Crédits ECTS *", filtre="int")
            self.s_pro = liste(self.map_pro.keys(), "Promotion *")
            self.s_sem = liste(self.map_sem.keys())
            for w in (self.c_code, self.c_int, self.c_cr, self.s_pro, self.s_sem):
                c.add_widget(w)
            c.add_widget(btn("Ajouter l'UE", self.ajouter_ue, couleur=OR, couleur_texte=BLEU_NUIT))
            self.ajouter(c)
            self.ajouter(titre_section("Liste des UE"))
            self.filtre = liste(["Toutes les promotions"] + list(self.map_pro.keys()))
            self.filtre.bind(text=lambda *x: self.afficher())
            self.zone = GridLayout(cols=1, spacing=dp(6), size_hint_y=None)
            self.zone.bind(minimum_height=self.zone.setter("height"))
            self.ajouter(self.filtre, self.zone)
            self.afficher()

        def afficher(self):
            a = self.appli
            ues = lister_ue(a.conn, self.map_pro.get(self.filtre.text), a.faculte_imposee())
            self.zone.clear_widgets()
            totaux = {}
            for u in ues:
                cle = "%s %s" % (u["promotion"], u["departement"])
                totaux[cle] = totaux.get(cle, 0) + u["credits"]
            for cle, tot in totaux.items():
                self.zone.add_widget(lbl("%s : %d crédits au total" % (cle, tot), 12, couleur=GRIS))
            for u in ues:
                self.zone.add_widget(btn("[b]%s[/b] - %s\n%s %s - Semestre %s - %d crédits" % (
                    u["code"], escape_markup(u["intitule"]), u["promotion"], escape_markup(u["departement"]),
                    u["semestre"], u["credits"]), (lambda x=u: self.editer(x)), couleur=BLANC,
                    couleur_texte=TEXTE, hauteur=62, align="left", markup=True, taille=13))

        def ajouter_ue(self):
            a = self.appli

            def fini(_):
                self.rafraichir()
            executer(lambda: ajouter_ue(a.conn, self.c_code.text, self.c_int.text, self.c_cr.text,
                                        self.map_pro.get(self.s_pro.text), self.map_sem.get(self.s_sem.text),
                                        a.utilisateur["login"]) or True, fini)

        def editer(self, u):
            a = self.appli
            c_int = champ("Intitulé", u["intitule"])
            c_cr = champ("Crédits", u["credits"], filtre="int")
            inv = {v: k for k, v in self.map_sem.items()}
            s_sem = liste(self.map_sem.keys(), inv.get(u["semestre"], ""))

            def enregistrer(p):
                executer(lambda: modifier_ue(a.conn, u["id"], c_int.text, c_cr.text,
                                             self.map_sem.get(s_sem.text), a.utilisateur["login"]) or True,
                         lambda _: (p.dismiss(), self.afficher()))

            def supprimer(p):
                executer(lambda: supprimer_ue(a.conn, u["id"], a.utilisateur["login"]) or True,
                         lambda _: (p.dismiss(), self.afficher()))
            popup_contenu("UE %s" % u["code"],
                          [c_int, c_cr, s_sem,
                           lbl("Modifier les crédits recalcule automatiquement tous les bilans.", 11,
                               couleur=(0.8, 0.85, 0.95, 1))],
                          [("Fermer", lambda p: p.dismiss(), BLEU_MOYEN), ("Supprimer", supprimer, ROUGE),
                           ("Enregistrer", enregistrer, OR)], hauteur=0.6)

    # ---------------- Structure académique ----------------
    class EcranStructure(EcranBase):
        titre = "Structure académique"
        permission = "ue_gerer"

        def construire(self):
            a = self.appli
            conn = a.conn
            auteur = a.utilisateur["login"]
            ok = lambda _: self.rafraichir()

            facs = lister_facultes(conn)
            c = carte()
            c.add_widget(titre_section("Facultés"))
            for f in facs:
                c.add_widget(lbl("- " + f["nom"], 13))
            n = champ("Nom de la faculté")
            c.add_widget(n)
            c.add_widget(btn("Ajouter la faculté",
                             lambda: executer(lambda: ajouter_faculte(conn, n.text, auteur) or True, ok)))
            self.ajouter(c)

            map_fac = {f["nom"]: f["id"] for f in facs}
            c = carte()
            c.add_widget(titre_section("Départements"))
            for d in lister_departements(conn):
                c.add_widget(lbl("- %s (%s)" % (d["nom"], d["faculte"]), 13))
            s_f = liste(map_fac.keys(), "Faculté")
            n2 = champ("Nom du département")
            c.add_widget(s_f)
            c.add_widget(n2)
            c.add_widget(btn("Ajouter le département", lambda: executer(
                lambda: ajouter_departement(conn, map_fac.get(s_f.text), n2.text, auteur) or True, ok)))
            self.ajouter(c)

            deps = lister_departements(conn)
            map_dep = {"%s (%s)" % (d["nom"], d["faculte"]): d["id"] for d in deps}
            c = carte()
            c.add_widget(titre_section("Promotions"))
            for p in lister_promotions(conn):
                c.add_widget(lbl("- %s (niveau %d)" % (p["libelle"], p["ordre"]), 13))
            s_d = liste(map_dep.keys(), "Département")
            n3 = champ("Nom (ex. L1)")
            o3 = champ("Niveau : 1, 2, 3...", filtre="int")
            for w in (s_d, n3, o3):
                c.add_widget(w)
            c.add_widget(btn("Ajouter la promotion", lambda: executer(
                lambda: ajouter_promotion(conn, map_dep.get(s_d.text), n3.text, o3.text, auteur) or True, ok)))
            self.ajouter(c)

            c = carte()
            c.add_widget(titre_section("Années académiques"))
            c.add_widget(lbl("Touchez une année pour la définir comme année en cours.", 11, couleur=GRIS))
            for an in lister_annees(conn):
                c.add_widget(btn(an["libelle"] + ("   (en cours)" if an["en_cours"] else ""),
                                 (lambda i=an["id"]: executer(lambda: definir_annee_en_cours(conn, i, auteur)
                                                              or True, ok)),
                                 couleur=OR if an["en_cours"] else BLEU_MOYEN,
                                 couleur_texte=BLEU_NUIT if an["en_cours"] else BLANC, hauteur=40))
            n4 = champ("Nouvelle année (ex. 2026-2027)")
            c.add_widget(n4)
            c.add_widget(btn("Ajouter l'année", lambda: executer(lambda: ajouter_annee(conn, n4.text, auteur)
                                                                  or True, ok)))
            self.ajouter(c)

            c = carte()
            c.add_widget(titre_section("Semestres"))
            for s in lister_semestres(conn):
                c.add_widget(lbl("- %d : %s" % (s["numero"], s["libelle"]), 13))
            n5 = champ("Numéro", filtre="int")
            l5 = champ("Libellé")
            c.add_widget(n5)
            c.add_widget(l5)
            c.add_widget(btn("Ajouter le semestre", lambda: executer(
                lambda: ajouter_semestre(conn, n5.text, l5.text, auteur) or True, ok)))
            self.ajouter(c)

    # ---------------- 8. Suivi des crédits ----------------
    class EcranCredits(EcranBase):
        titre = "Suivi des crédits"
        permission = "etudiants_lire"

        def construire(self):
            self.filtres = Filtres(self.appli, self.afficher)
            self.ajouter(*self.filtres.widgets)
            self.zone = GridLayout(cols=1, spacing=dp(6), size_hint_y=None)
            self.zone.bind(minimum_height=self.zone.setter("height"))
            self.ajouter(self.zone)
            self.afficher()

        def afficher(self):
            a = self.appli
            f = self.filtres.valeurs()
            items = bilans_etudiants(a.conn, **f)
            self.zone.clear_widgets()
            tp = sum(i["bilan"]["credits_prevus"] for i in items)
            tc = sum(i["bilan"]["credits_capitalises"] for i in items)
            tn = sum(i["bilan"]["credits_non_capitalises"] for i in items)
            r = carte(4)
            r.add_widget(lbl("%d étudiant(s)" % len(items), 14, gras=True))
            r.add_widget(lbl("Prévus : %d   Capitalisés : %d   Non capitalisés : %d" % (tp, tc, tn), 13))
            r.add_widget(barre(tc / tp if tp else 0, OR))
            self.zone.add_widget(r)
            for it in items[:200]:
                e, b = it["etudiant"], it["bilan"]
                c = carte(3)
                c.add_widget(btn("[b]%s[/b] - %s  (%s)" % (escape_markup(e["matricule"]),
                                                           escape_markup(nom_complet(e)), e["promotion"]),
                                 (lambda i=e["id"]: self.ouvrir(i)), couleur=BLANC, couleur_texte=BLEU_NUIT,
                                 hauteur=36, align="left", markup=True, taille=13))
                c.add_widget(lbl("Prévus %d | Capit. %d | Non cap. %d | Restants %d"
                                 % (b["credits_prevus"], b["credits_capitalises"],
                                    b["credits_non_capitalises"], b["credits_restants"]), 12))
                c.add_widget(rangee(barre(b["progression"] / 100.0, COULEUR_NIVEAU[it["niveau"]]),
                                    Label(text="%s %%" % fmt(round(b["progression"])), color=TEXTE,
                                          font_size=sp(12), size_hint_x=None, width=dp(48)),
                                    hauteur=16))
                self.zone.add_widget(c)

        def ouvrir(self, eid):
            self.appli.contexte["etudiant_id"] = eid
            self.appli.aller("profil")

    # ---------------- 9. Alertes ----------------
    class EcranAlertes(EcranBase):
        titre = "Alertes académiques"
        permission = "alertes"

        def construire(self):
            self.s_niv = liste(["Tous les niveaux de risque", "Risque élevé", "Risque modéré", "Risque faible"])
            self.s_niv.bind(text=lambda *x: self.afficher())
            self.filtres = Filtres(self.appli, self.afficher)
            self.ajouter(self.s_niv, *self.filtres.widgets)
            self.zone = GridLayout(cols=1, spacing=dp(8), size_hint_y=None)
            self.zone.bind(minimum_height=self.zone.setter("height"))
            self.ajouter(self.zone)
            self.afficher()

        def afficher(self):
            a = self.appli
            items = [i for i in bilans_etudiants(a.conn, **self.filtres.valeurs()) if i["niveau"] > 0]
            choix = {"Risque élevé": 3, "Risque modéré": 2, "Risque faible": 1}.get(self.s_niv.text)
            if choix:
                items = [i for i in items if i["niveau"] == choix]
            items.sort(key=lambda i: (-i["niveau"], -i["bilan"]["credits_non_capitalises"]))
            self.zone.clear_widgets()
            self.zone.add_widget(lbl("%d alerte(s)" % len(items), 13, couleur=GRIS))
            for it in items[:200]:
                e = it["etudiant"]
                c = carte(4)
                c.add_widget(barre(1, COULEUR_NIVEAU[it["niveau"]], hauteur=6))
                c.add_widget(lbl(etiquette_niveau(it["niveau"]), 14, markup=True))
                c.add_widget(lbl("%s - %s (%s %s)" % (e["matricule"], nom_complet(e), e["promotion"],
                                                      e["departement"]), 13, gras=True))
                for r in it["raisons"]:
                    c.add_widget(lbl("- " + r, 12))
                c.add_widget(btn("Voir le profil", (lambda i=e["id"]: self.ouvrir(i)), couleur=BLEU_MOYEN,
                                 hauteur=38))
                self.zone.add_widget(c)

        def ouvrir(self, eid):
            self.appli.contexte["etudiant_id"] = eid
            self.appli.aller("profil")

    # ---------------- 10. Rapports ----------------
    class EcranRapports(EcranBase):
        titre = "Rapports"
        permission = "rapports"

        def construire(self):
            a = self.appli
            self.filtres = Filtres(a, lambda: None)
            self.ajouter(titre_section("Filtres"), *self.filtres.widgets)
            for titre, fonction in (("Liste des étudiants à risque", rapport_risques),
                                    ("Crédits non capitalisés", rapport_credits_nc),
                                    ("Suivi des crédits (synthèse)", rapport_suivi)):
                c = carte()
                c.add_widget(lbl(titre, 15, couleur=BLEU_NUIT, gras=True))
                c.add_widget(rangee(btn("PDF", (lambda f=fonction: self.generer(f, "pdf")), couleur=OR,
                                        couleur_texte=BLEU_NUIT),
                                    btn("CSV", (lambda f=fonction: self.generer(f, "csv")), couleur=BLEU_MOYEN)))
                self.ajouter(c)
            c = carte()
            c.add_widget(lbl("Fiche académique individuelle", 15, couleur=BLEU_NUIT, gras=True))
            self.c_mat = champ("Matricule de l'étudiant")
            c.add_widget(self.c_mat)
            c.add_widget(rangee(btn("PDF", lambda: self.fiche("pdf"), couleur=OR, couleur_texte=BLEU_NUIT),
                                btn("CSV", lambda: self.fiche("csv"), couleur=BLEU_MOYEN)))
            self.ajouter(c)
            self.ajouter(lbl("Les fichiers sont enregistrés dans :\n%s\nPour imprimer : ouvrez le PDF "
                             "avec votre lecteur PDF, puis Imprimer ou Partager." % EXPORT_DIR, 12, couleur=GRIS))

        def generer(self, fonction, fmt_):
            a = self.appli
            f = self.filtres.valeurs()
            executer(lambda: exporter_rapport(fonction(a.conn, **f), fmt_),
                     lambda chemin: (journaliser(a.conn, a.utilisateur["login"], "Rapport exporté",
                                                 os.path.basename(chemin)),
                                     message("Rapport généré", chemin)))

        def fiche(self, fmt_):
            a = self.appli
            e = obtenir_etudiant_par_matricule(a.conn, self.c_mat.text)
            if e is None or (a.faculte_imposee() and e["faculte_id"] != a.faculte_imposee()):
                message("Introuvable", "Aucun étudiant accessible avec ce matricule.")
                return
            executer(lambda: exporter_rapport(rapport_fiche(a.conn, e["id"]), fmt_),
                     lambda chemin: message("Fiche générée", chemin))

    # ---------------- 11. Utilisateurs ----------------
    class EcranUtilisateurs(EcranBase):
        titre = "Utilisateurs"
        permission = "utilisateurs"

        def construire(self):
            a = self.appli
            self.map_role = {v: k for k, v in ROLES.items()}
            self.map_fac = {f["nom"]: f["id"] for f in lister_facultes(a.conn)}
            c = carte(8)
            c.add_widget(titre_section("Nouveau compte"))
            self.c_login = champ("Identifiant *")
            self.c_nom = champ("Nom complet *")
            self.s_role = liste(self.map_role.keys(), "Rôle *")
            self.s_fac = liste(self.map_fac.keys(), "Faculté (responsable de faculté)")
            self.c_m1 = champ("Mot de passe provisoire *", mdp=True)
            self.c_m2 = champ("Confirmer le mot de passe *", mdp=True)
            for w in (self.c_login, self.c_nom, self.s_role, self.s_fac, self.c_m1, self.c_m2):
                c.add_widget(w)
            c.add_widget(lbl("L'utilisateur devra changer ce mot de passe à sa première connexion.",
                             11, couleur=GRIS))
            c.add_widget(btn("Créer le compte", self.creer, couleur=OR, couleur_texte=BLEU_NUIT))
            self.ajouter(c)
            self.ajouter(titre_section("Comptes existants"))
            for u in lister_utilisateurs(a.conn):
                texte = "[b]%s[/b] - %s\n%s%s  -  %s%s" % (
                    escape_markup(u["login"]), escape_markup(u["nom"]), ROLES.get(u["role"], u["role"]),
                    " (%s)" % escape_markup(u["faculte"]) if u["faculte"] else "",
                    "[color=#2a9454]actif[/color]" if u["actif"] else "[color=#cc2e2e]désactivé[/color]",
                    "  [color=#e6731a][DÉMO][/color]" if u["demo"] else "")
                self.ajouter(btn(texte, (lambda x=u: self.gerer(x)), couleur=BLANC, couleur_texte=TEXTE,
                                 hauteur=66, align="left", markup=True, taille=13))

        def creer(self):
            a = self.appli
            if self.c_m1.text != self.c_m2.text:
                message("Erreur", "Les mots de passe ne correspondent pas.")
                return
            executer(lambda: creer_utilisateur(a.conn, self.c_login.text, self.c_nom.text,
                                               self.map_role.get(self.s_role.text), self.c_m1.text,
                                               self.map_fac.get(self.s_fac.text), doit_changer=1,
                                               auteur=a.utilisateur["login"]) or True,
                     lambda _: (self.rafraichir(), message("Compte créé", "Le compte a été créé.")))

        def gerer(self, u):
            a = self.appli
            nouveau = champ("Nouveau mot de passe provisoire", mdp=True)

            def basculer(p):
                executer(lambda: basculer_actif(a.conn, u["id"], a.utilisateur) or True,
                         lambda _: (p.dismiss(), self.rafraichir()))

            def reinit(p):
                executer(lambda: changer_mdp(a.conn, u["id"], nouveau.text, a.utilisateur["login"],
                                             obliger_changement=1) or True,
                         lambda _: (p.dismiss(), message("Fait", "Mot de passe réinitialisé. "
                                                         "Il devra être changé à la prochaine connexion.")))
            popup_contenu("Compte " + u["login"],
                          [lbl("%s - %s" % (u["nom"], ROLES.get(u["role"], u["role"])), 14, couleur=BLANC),
                           nouveau],
                          [("Fermer", lambda p: p.dismiss(), BLEU_MOYEN),
                           ("Désactiver" if u["actif"] else "Activer", basculer, ROUGE if u["actif"] else VERT),
                           ("Réinit. mdp", reinit, OR)], hauteur=0.5)

    # ---------------- 12. Paramètres ----------------
    class EcranParametres(EcranBase):
        titre = "Paramètres"

        def construire(self):
            a = self.appli
            c = carte()
            c.add_widget(titre_section("Mon compte"))
            c.add_widget(lbl("%s (%s)" % (a.utilisateur["login"], ROLES[a.utilisateur["role"]]), 13))
            c.add_widget(btn("Changer mon mot de passe", lambda: popup_changer_mdp()))
            self.ajouter(c)

            if a.peut("parametres"):
                p = lire_parametres(a.conn)
                c = carte(6)
                c.add_widget(titre_section("Règles académiques et seuils d'alerte"))
                c.add_widget(lbl("Valeurs par défaut du prototype : elles doivent être remplacées par "
                                 "celles du règlement académique officiel de l'UOC.", 12, couleur=ORANGE))
                self.champs = {}
                for cle, _, libelle in PARAMETRES_DEFAUT:
                    c.add_widget(lbl(libelle, 12, couleur=GRIS))
                    self.champs[cle] = champ(libelle, fmt(p[cle]), filtre="float")
                    c.add_widget(self.champs[cle])
                c.add_widget(btn("Enregistrer les règles", self.enregistrer, couleur=OR, couleur_texte=BLEU_NUIT))
                self.ajouter(c)

            if a.peut("sauvegarde"):
                c = carte()
                c.add_widget(titre_section("Sauvegarde et restauration"))
                c.add_widget(btn("Créer une sauvegarde maintenant", self.sauvegarder))
                fichiers = lister_sauvegardes()[:5]
                if fichiers:
                    c.add_widget(lbl("Touchez une sauvegarde pour la restaurer :", 12, couleur=GRIS))
                for f in fichiers:
                    c.add_widget(btn(os.path.basename(f), (lambda x=f: self.restaurer(x)), couleur=BLEU_MOYEN,
                                     hauteur=40, taille=12))
                c.add_widget(lbl("Dossier : " + SAUVEGARDE_DIR, 11, couleur=GRIS))
                self.ajouter(c)

                n = a.conn.execute("SELECT COUNT(*) FROM etudiants WHERE demo=1").fetchone()[0]
                if n:
                    c = carte()
                    c.add_widget(titre_section("Données de démonstration"))
                    c.add_widget(lbl("%d étudiants fictifs sont présents." % n, 13))
                    c.add_widget(btn("Supprimer les étudiants de démonstration", self.suppr_demo, couleur=ROUGE))
                    self.ajouter(c)

                c = carte(2)
                c.add_widget(titre_section("Journal des modifications (30 dernières)"))
                for j in lire_journal(a.conn, 30):
                    c.add_widget(lbl("%s  %s : %s %s" % (j["date"], j["utilisateur"] or "", j["action"],
                                                        ("(" + j["details"] + ")") if j["details"] else ""),
                                     11, couleur=GRIS))
                self.ajouter(c)

            c = carte(2)
            c.add_widget(titre_section("À propos"))
            c.add_widget(lbl("%s - version %s\nBase de données : %s" % (APP_NOM, VERSION, DB_PATH), 11,
                             couleur=GRIS))
            self.ajouter(c)

        def enregistrer(self):
            a = self.appli
            executer(lambda: enregistrer_parametres(a.conn, {k: w.text for k, w in self.champs.items()},
                                                    a.utilisateur["login"]) or True,
                     lambda _: message("Enregistré", "Règles mises à jour. Les bilans et alertes sont "
                                       "recalculés automatiquement."))

        def sauvegarder(self):
            a = self.appli
            executer(lambda: sauvegarder(a.conn, a.utilisateur["login"]),
                     lambda chemin: (self.rafraichir(), message("Sauvegarde créée", chemin)))

        def restaurer(self, fichier):
            a = self.appli

            def faire():
                if not verifier_sauvegarde(fichier):
                    message("Erreur", "Ce fichier de sauvegarde est invalide.")
                    return
                securite = sauvegarder(a.conn, a.utilisateur["login"])
                a.conn.close()
                try:
                    restaurer(fichier)
                finally:
                    a.conn = connexion_db()
                    creer_schema(a.conn)
                journaliser(a.conn, a.utilisateur["login"], "Base restaurée", os.path.basename(fichier))
                a.deconnecter()
                message("Restauration terminée", "La base a été restaurée. Reconnectez-vous.\n"
                        "Copie de sécurité de l'état précédent :\n" + securite)
            confirmer("Restaurer", "Remplacer toutes les données actuelles par la sauvegarde\n%s ?\n"
                      "Une copie de sécurité de l'état actuel sera faite avant." % os.path.basename(fichier),
                      lambda: executer(faire))

        def suppr_demo(self):
            a = self.appli
            confirmer("Données de démonstration", "Supprimer tous les étudiants fictifs et leurs notes ?",
                      lambda: executer(lambda: supprimer_donnees_demo(a.conn, a.utilisateur["login"]),
                                       lambda n: (self.rafraichir(), message("Fait", "%d dossiers supprimés." % n))))

    # ---------------- Application ----------------
    class UOCApp(App):
        def build(self):
            self.title = APP_NOM
            preparer_dossiers()
            if EST_APK:
                # Android 10 et moins : demander l'accès au stockage partagé
                try:
                    from android.permissions import request_permissions, Permission
                    request_permissions([Permission.WRITE_EXTERNAL_STORAGE,
                                         Permission.READ_EXTERNAL_STORAGE],
                                        lambda *args: preparer_dossiers())
                except Exception:
                    pass
            self.conn = connexion_db()
            initialiser(self.conn)
            self.utilisateur = None
            self.contexte = {}
            self.echecs = 0
            self.bloque_jusqua = 0
            self.sm = ScreenManager(transition=FadeTransition(duration=0.15))
            for nom, classe in (("splash", EcranSplash), ("connexion", EcranConnexion),
                                ("tableau", EcranTableau), ("etudiants", EcranEtudiants),
                                ("form_etudiant", EcranFormEtudiant), ("profil", EcranProfil),
                                ("ue", EcranUE), ("structure", EcranStructure), ("credits", EcranCredits),
                                ("alertes", EcranAlertes), ("rapports", EcranRapports),
                                ("utilisateurs", EcranUtilisateurs), ("parametres", EcranParametres)):
                self.sm.add_widget(classe(name=nom))
            Window.bind(on_keyboard=self.touche)
            return self.sm

        def touche(self, fenetre, cle, *args):
            # bouton « retour » d'Android (code 27) : revenir en arrière au lieu de quitter
            if cle == 27:
                ecran = self.sm.current_screen
                if self.sm.current not in ("splash", "connexion", "tableau") and getattr(ecran, "retour", None):
                    ecran.revenir()
                    return True
            return False

        def peut(self, permission):
            return bool(self.utilisateur) and permission in PERMISSIONS.get(self.utilisateur["role"], set())

        def faculte_imposee(self):
            u = self.utilisateur
            return u["faculte_id"] if u and u["role"] == "resp_faculte" else None

        def aller(self, nom):
            if nom not in ("splash", "connexion") and self.utilisateur is None:
                nom = "connexion"
            if self.sm.current == nom:
                self.sm.current_screen.rafraichir()
            else:
                self.sm.current = nom

        def deconnecter(self):
            if self.utilisateur:
                journaliser(self.conn, self.utilisateur["login"], "Déconnexion")
            self.utilisateur = None
            self.contexte = {}
            self.aller("connexion")

        def on_pause(self):
            return True

        def on_stop(self):
            try:
                self.conn.close()
            except Exception:
                pass

    UOCApp().run()


if __name__ == "__main__":
    lancer_application()
