"""Rapport après rédaction : corrections du designer, propositions de l'IA, mise à jour d'une version précédente."""
import copy
import io

import pytest
from docx import Document
from fastapi.testclient import TestClient

import serveur.api as api
from audit_ergo import revision
from audit_ergo.lecture import lire_audit
from audit_ergo.rapport import ecrire_docx, rediger
from conftest import CONSTAT_VALIDE
from test_api import SUGGESTION, FauxModele, attendre, deposer
from test_rapport import POINT_FORT, PROBLEMES, SYNTHESE, THEMES, texte_docx
from test_suggestion import FauxClient

NOUVEAU = {"ecran": "Compte", "constat": "Le mot de passe oublié renvoie vers une page vide.", "critere": "ERR-02",
           "gravite": 3, "recommandation": "Afficher le formulaire de réinitialisation."}


@pytest.fixture
def rapport(audit_xlsx, ref):
    return rediger(lire_audit(audit_xlsx(PROBLEMES + [POINT_FORT])), ref, FauxClient(THEMES, SYNTHESE), "fr", cache=None)


def docx_octets(r, ref):
    flux = io.BytesIO()
    ecrire_docx(r, flux, ref)
    return flux.getvalue()


# --- Corrections ------------------------------------------------------------------------------------------

def test_tout_se_corrige(rapport, ref):
    r = rapport
    revision.modifier(r, "libelles.s1", "Ce qu'il faut retenir")
    revision.modifier(r, "contexte.produit", "Boutique en ligne")
    revision.modifier(r, "recommandations.0.impact", "modere")
    revision.modifier(r, "recommandations.0.effort", "eleve")
    revision.modifier(r, "recommandations.0.pistes", ["Piste A", " "])
    revision.modifier(r, "recommandations.0.themes", [1])
    revision.modifier(r, "suites.0.horizon", "long")
    i = revision.ajouter(r, "quick_wins", "Raccourcir le formulaire")
    revision.modifier(r, f"quick_wins.{i}.valeur", "Inscription plus rapide")
    revision.deplacer(r, f"quick_wins.{i}", -1)
    titre = r.recommandations[1].titre
    revision.supprimer(r, "recommandations.1")
    assert r.modifie and r.supprimes == [titre] and len(r.recommandations) == 1
    assert r.recommandations[0].impact == "modere" and r.recommandations[0].pistes == ["Piste A"]
    assert r.recommandations[0].themes == [r.themes[1]]
    assert {"impact", "effort", "pistes", "themes"} <= r.recommandations[0].figes
    assert r.quick_wins[0].titre == "Raccourcir le formulaire" and r.suites[0].horizon == "long"
    assert r.l("s1") == "Ce qu'il faut retenir" and r.contexte["produit"] == "Boutique en ligne"
    revision.modifier(r, "libelles.s1", "")  # vide : libellé d'origine
    assert r.l("s1") == "Synthèse générale"

    for chemin, valeur in (("recommandations.0.impact", "enorme"), ("libelles.inconnu", "x"),
                           ("contexte.mot_de_passe", "x"), ("recommandations.0.themes", [9]),
                           ("themes.0.problemes", "x"), ("quick_wins.9.titre", "x")):
        with pytest.raises(ValueError):
            revision.modifier(r, chemin, valeur)
    with pytest.raises(ValueError):
        revision.ajouter(r, "themes")

    texte = texte_docx(io.BytesIO(docx_octets(r, ref)))
    assert "Boutique en ligne" in texte and "Raccourcir le formulaire" in texte and "Piste A" in texte


def test_contenu_embarque_dans_les_exports(rapport, ref):
    revision.modifier(rapport, "resume", "Résumé validé.")
    d = revision.lire_contenu("rapport.docx", docx_octets(rapport, ref))
    assert d["format"] == "audit-ergo-rapport" and d["resume"] == "Résumé validé." and "resume" in d["figes"]
    assert d["themes"][0]["constats"][0]["constat"]
    page = f'<html><body><script type="application/json" id="audit-ergo-rapport">{revision.contenu_json(rapport)}' \
           f'</script></body></html>'
    assert revision.lire_contenu("rapport.html", page.encode())["resume"] == "Résumé validé."
    assert "<" not in revision.contenu_json(rapport)
    # Le document Word s'ouvre normalement
    assert Document(io.BytesIO(docx_octets(rapport, ref))).paragraphs
    for nom, octets in (("vieux.html", b"<html>rapport</html>"), ("x.docx", b"PK pas un zip"),
                        ("autre.docx", docx_octets_vide())):
        with pytest.raises(revision.ContenuIllisible):
            revision.lire_contenu(nom, octets)


def docx_octets_vide():
    flux = io.BytesIO()
    Document().save(flux)
    return flux.getvalue()


# --- Mise à jour ------------------------------------------------------------------------------------------

def audit_v2(audit_xlsx):
    """Nouvelle version de l'audit : le problème du menu (C5) est corrigé, un nouveau problème apparaît."""
    return lire_audit(audit_xlsx(PROBLEMES[:4] + [NOUVEAU, POINT_FORT], nom="audit_v2.xlsx"))


def test_mise_a_jour_sans_ia(rapport, ref, audit_xlsx):
    revision.modifier(rapport, "resume", "Résumé du designer.")
    precedent = revision.contenu(rapport)
    r = revision.mettre_a_jour(audit_v2(audit_xlsx), ref, precedent, None, "fr")
    titres = [t.titre for t in r.themes]
    assert "Gestion des erreurs" in titres and "Retour d'information" in titres
    assert "Autres constats" not in titres  # C5, son seul constat, a été corrigé
    erreurs = next(t for t in r.themes if t.titre == "Gestion des erreurs")
    assert erreurs.description == "Erreurs mal expliquées."  # texte repris
    assert any(NOUVEAU["constat"] in p.constat for t in r.themes for p in t.problemes)  # nouveau constat rattaché
    assert r.resume == "Résumé du designer." and "resume" in r.figes
    assert [c.titre for c in r.recommandations] == [c.titre for c in rapport.recommandations]
    assert not r.ia and r.mise_a_jour and not revision.propositions(r)[0]


def test_mise_a_jour_avec_ia(rapport, ref, audit_xlsx):
    revision.modifier(rapport, "impact", "Impact validé par le designer.")
    revision.supprimer(rapport, "recommandations.1")  # « Harmoniser les retours »
    precedent = revision.contenu(rapport)

    themes = copy.deepcopy(THEMES)
    themes["themes"][0]["constats"] = ["C2", "C4", "C5"]  # le nouveau constat (C5 dans la v2) rejoint les erreurs
    themes["themes"][0]["description"] = "Erreurs mal expliquées, jusque dans le compte."
    synthese = copy.deepcopy(SYNTHESE)
    synthese["synthese"]["resume"] = "Résumé mis à jour."
    synthese["synthese"]["impact"] = "L'IA réécrit l'impact."
    synthese["recommandations"].append({"titre": "Revoir le compte", "objectif": "O3", "importance": "I3",
                                        "benefices": "B3", "problemes_resolus": "P3", "themes": ["T1"],
                                        "impact": "moyen", "effort": "faible"})
    client = FauxClient(themes, synthese)
    r = revision.mettre_a_jour(audit_v2(audit_xlsx), ref, precedent, client, "fr", cache=None)
    assert r.ia and not r.erreur

    donnees_themes, donnees_synthese = (a["messages"][-1]["content"] for a in client.appels)
    assert "Ancienne thématique 1 – Gestion des erreurs" in donnees_themes
    assert "MISE À JOUR" in client.appels[1]["messages"][0]["content"]
    assert "impact [VALIDÉ] : Impact validé par le designer." in donnees_synthese
    assert "ne pas reproposer) : Harmoniser les retours" in donnees_synthese

    anciens, nouveaux = revision.propositions(r)
    assert r.impact == "Impact validé par le designer."  # figé : repris tel quel
    assert anciens["resume"] == rapport.resume and r.resume == "Résumé mis à jour."  # proposition à relire
    i = next(i for i, t in enumerate(r.themes) if t.titre == "Gestion des erreurs")
    assert anciens[f"themes.{i}.description"] == "Erreurs mal expliquées."
    assert [c.titre for c in r.recommandations] == ["Refondre la gestion des erreurs", "Revoir le compte"]
    assert nouveaux == ["recommandations.1"]  # supprimée par le designer : pas reproposée ; nouvelle : à accepter

    revision.refuser(r, "resume")  # retour au texte d'avant, qui devient figé
    assert r.resume == rapport.resume and "resume" in r.figes
    revision.accepter(r, f"themes.{i}.description")
    assert r.themes[i].description.endswith("dans le compte.")
    revision.refuser(r, "recommandations.1")  # partie ajoutée refusée : supprimée et retenue
    assert [c.titre for c in r.recommandations] == ["Refondre la gestion des erreurs"]
    assert "Revoir le compte" in r.supprimes
    revision.tout_accepter(r)
    assert revision.propositions(r) == ({}, [])


def test_mise_a_jour_repli_si_l_ia_echoue(rapport, ref, audit_xlsx):
    import openai

    from test_suggestion import erreur_api
    precedent = revision.contenu(rapport)
    r = revision.mettre_a_jour(audit_v2(audit_xlsx), ref, precedent,
                               FauxClient(THEMES, erreur_api(openai.InternalServerError, 500, "panne")), "fr",
                               cache=None)
    assert not r.ia and "500" in r.erreur
    assert r.resume == rapport.resume and r.recommandations[0].themes  # liens avec les thématiques gardés


# --- API ------------------------------------------------------------------------------------------------------

@pytest.fixture
def client(ref, monkeypatch):
    modele = FauxModele(SUGGESTION, prompt_tokens=20000)
    monkeypatch.setattr(api, "client_ou_none", lambda *a, **k: modele)
    monkeypatch.setattr(api, "ia_configuree", lambda: True)
    return TestClient(api.creer_app(ref))


def test_api_corrections_et_mise_a_jour(client, audit_xlsx):
    e = deposer(client, audit_xlsx([CONSTAT_VALIDE, {**CONSTAT_VALIDE, "ecran": "Panier", "gravite": 4}])).json()
    url = f"/api/audits/{e['id']}/rapport"
    assert client.post(f"{url}/mise-a-jour", data={"ia": "false"}).status_code == 404  # rien à mettre à jour
    attendre(client, client.post(url, json={"ia": False, "langue": "fr"}).json())

    r = client.patch(url, json={"chemin": "libelles.titre", "valeur": "Audit de la boutique"}).json()
    assert r["libelles"]["titre"] == "Audit de la boutique" and r["libelles_perso"] == ["titre"]
    r = client.patch(url, json={"chemin": "contexte.produit", "valeur": "Boutique"}).json()
    assert r["faits"]["contexte"]["produit"] == "Boutique"
    r = client.patch(url, json={"chemin": "suites", "valeur": "Former l'équipe", "action": "ajouter"}).json()
    assert r["suites"][-1]["titre"] == "Former l'équipe"
    n = len(r["suites"])
    r = client.patch(url, json={"chemin": f"suites.{n - 1}", "action": "supprimer"}).json()
    assert len(r["suites"]) == n - 1
    r = client.patch(url, json={"chemin": "recommandations.0.themes", "valeur": [0]}).json()
    assert r["recommandations"][0]["themes"] == [0]
    assert client.patch(url, json={"chemin": "x", "action": "inconnue"}).status_code == 400
    assert client.get(f"{url}/contenu").json()["libelles_perso"] == {"titre": "Audit de la boutique"}

    # Mise à jour à partir du rapport Word exporté
    word = client.get(f"{url}.docx").content
    r = attendre(client, client.post(f"{url}/mise-a-jour", data={"ia": "false", "langue": "fr"},
                                     files={"fichier": ("ancien.docx", word)}).json())
    assert r["libelles"]["titre"] == "Audit de la boutique" and r["mise_a_jour"]
    # … ou du rapport de l'application, avec l'IA
    r = attendre(client, client.post(f"{url}/mise-a-jour", data={"langue": "fr"}).json())
    assert r["ia"] and client.get(f"/api/audits/{e['id']}").json()["rapport"] == "a_jour"

    mauvais = client.post(f"{url}/mise-a-jour", data={"ia": "false"}, files={"fichier": ("x.html", b"<p>non</p>")})
    assert mauvais.status_code == 400 and "illisible" in mauvais.json()["detail"]


def test_api_historique_des_versions(client, audit_xlsx):
    e = deposer(client, audit_xlsx([CONSTAT_VALIDE, {**CONSTAT_VALIDE, "ecran": "Panier", "gravite": 4}])).json()
    url = f"/api/audits/{e['id']}/rapport"
    assert client.get(f"{url}/versions").json() == {"versions": []}
    attendre(client, client.post(url, json={"ia": False, "langue": "fr"}).json())
    client.patch(url, json={"chemin": "resume", "valeur": "Version 1 du designer."})
    attendre(client, client.post(url, json={"ia": False, "langue": "fr"}).json())  # régénéré : v1 archivée
    attendre(client, client.post(f"{url}/mise-a-jour", data={"ia": "false", "langue": "fr"}).json())

    versions = client.get(f"{url}/versions").json()["versions"]
    assert [v["remplace_par"] for v in versions] == ["mise_a_jour", "generation"]
    assert versions[1]["resume"] == "Version 1 du designer." and versions[1]["modifie"]
    assert client.get(f"{url}/versions/1").json()["resume"] == "Version 1 du designer."
    assert client.get(f"{url}/versions/9").status_code == 404

    r = client.post(f"{url}/versions/1/restaurer").json()
    assert r["resume"] == "Version 1 du designer."
    assert [v["remplace_par"] for v in client.get(f"{url}/versions").json()["versions"]] == ["restauration", "mise_a_jour"]
    assert client.get(f"/api/audits/{e['id']}").json()["rapport"] == "a_jour"  # audit inchangé

    # L'historique survit à une réouverture de l'audit
    client.app.state.sessions.clear()
    assert len(client.get(f"{url}/versions").json()["versions"]) == 2
