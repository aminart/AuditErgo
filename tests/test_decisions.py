"""Décisions du designer sur les propositions de l'IA : gardées d'une analyse à l'autre, refus pris en compte."""
import pytest
from fastapi.testclient import TestClient

import serveur.api as api
import test_api
from conftest import CONSTAT_VALIDE
from test_api import SUGGESTION, FauxModele, attendre, deposer


@pytest.fixture
def modele(monkeypatch):
    m = FauxModele(SUGGESTION, prompt_tokens=20000)
    monkeypatch.setattr(api, "client_ou_none", lambda *a, **k: m)
    monkeypatch.setattr(api, "ia_configuree", lambda: True)
    return m


@pytest.fixture
def client(ref, modele):
    return TestClient(api.creer_app(ref))


def analyser(client, id_, **options):
    return attendre(client, client.post(f"/api/audits/{id_}/ia", json={"langue": "fr", **options}).json())


def decider(client, id_, ligne, *decisions):
    r = client.post(f"/api/audits/{id_}/decisions", json={"langue": "fr", "decisions": [
        {"ligne": ligne, "champ": champ, "action": action, **({"valeur": valeur} if valeur is not None else {})}
        for champ, action, valeur in decisions]})
    assert r.status_code == 200, r.text
    return r.json()


def test_un_refus_n_est_pas_repropose(client, modele, audit_xlsx):
    """Gravité refusée, recommandation corrigée : après une nouvelle analyse, la gravité refusée ne revient pas,
    la correction est gardée, et l'IA est prévenue de ce que le designer a refusé."""
    e = deposer(client, audit_xlsx([{"ecran": "Paiement", "constat": CONSTAT_VALIDE["constat"]}])).json()
    e = analyser(client, e["id"])
    c = e["constats"][0]
    assert {"gravite", "recommandation", "critere"} <= set(c["completions"])

    e = decider(client, e["id"], c["ligne"], ("gravite", "refuser", None),
                ("recommandation", "modifier", "Désactiver le bouton pendant le paiement."),
                ("critere", "valider", None))
    c = e["constats"][0]
    assert c["refus"] == {"gravite": ["Élevée"]}

    appels = len(modele.appels)
    e = analyser(client, e["id"], forcer=True)
    c = e["constats"][0]
    assert len(modele.appels) == appels + 1
    message = modele.appels[-1]["messages"][-1]["content"]
    assert "déjà refusées par le designer" in message and "« Élevée »" in message
    assert "gravite" not in c["completions"] and c["valeurs"]["gravite"] is None  # pas reproposée
    assert c["valeurs"]["recommandation"] == "Désactiver le bouton pendant le paiement."
    assert c["completions"]["recommandation"]["origine"] == "valide"
    assert c["completions"]["critere"]["origine"] == "valide"
    assert e["a_valider"] == sum(1 for x in c["completions"].values() if x["origine"] != "valide")

    # Les décisions survivent à une réouverture de l'audit (historique)
    client.app.state.sessions.clear()
    rouvert = client.get(f"/api/audits/{e['id']}").json()
    assert rouvert["constats"][0]["refus"] == {"gravite": ["Élevée"]}


def test_une_autre_proposition_reste_proposee(client, modele, audit_xlsx, monkeypatch):
    """Seule la valeur refusée est écartée : si l'IA propose autre chose, c'est une nouvelle proposition."""
    e = deposer(client, audit_xlsx([{"ecran": "Paiement", "constat": CONSTAT_VALIDE["constat"]}])).json()
    e = analyser(client, e["id"])
    c = e["constats"][0]
    decider(client, e["id"], c["ligne"], ("gravite", "refuser", None))
    monkeypatch.setattr(test_api, "SUGGESTION", dict(SUGGESTION, gravite={"valeur": 2, "justification": "Gêne."}))
    e = analyser(client, e["id"], forcer=True)
    g = e["constats"][0]["completions"]["gravite"]
    assert g["origine"] == "ia" and g["valeur"] == "Moyenne"


def test_ignorer_un_avis_de_l_ia(client, modele, audit_xlsx):
    """« Ignorer » un écart entre la saisie et l'avis de l'IA : il n'est plus signalé, même après réanalyse."""
    constat = {**CONSTAT_VALIDE, "critere": "GUI-01 – Incitation (Prompting)", "gravite": 2}
    e = deposer(client, audit_xlsx([constat])).json()
    e = analyser(client, e["id"])
    c = e["constats"][0]
    assert c["ecarts_ia"]["critere"] and e["ia"]["criteres_a_revoir"] == 1

    e = decider(client, e["id"], c["ligne"], ("critere", "ignorer", None))
    c = e["constats"][0]
    assert not c["ecarts_ia"]["critere"] and c["avis_ignores"] == ["critere"]
    assert e["ia"]["criteres_a_revoir"] == 0

    e = analyser(client, e["id"], forcer=True)
    assert "« GUI-03 »" in modele.appels[-1]["messages"][-1]["content"]
    assert not e["constats"][0]["ecarts_ia"]["critere"]

    # « Reconsidérer » : l'écart est de nouveau signalé
    e = decider(client, e["id"], c["ligne"], ("critere", "reconsiderer", None))
    assert e["constats"][0]["ecarts_ia"]["critere"] and e["constats"][0]["avis_ignores"] == []
    assert e["constats"][0]["refus"] == {}


def test_un_avis_adopte_reste_adopte(client, modele, audit_xlsx):
    constat = {**CONSTAT_VALIDE, "critere": "GUI-01 – Incitation (Prompting)", "gravite": 2}
    e = deposer(client, audit_xlsx([constat])).json()
    e = analyser(client, e["id"])
    c = e["constats"][0]
    decider(client, e["id"], c["ligne"], ("gravite", "adopter", None))
    e = analyser(client, e["id"], forcer=True)
    c = e["constats"][0]
    assert c["gravite"] == 3 and c["completions"]["gravite"]["adopte"]
    # Revenir à sa saisie : plus d'adoption après la réanalyse suivante
    decider(client, e["id"], c["ligne"], ("gravite", "refuser", None))
    e = analyser(client, e["id"], forcer=True)
    assert e["constats"][0]["gravite"] == 2


def test_ignorer_sans_avis_refuse(client, audit_xlsx):
    e = deposer(client, audit_xlsx([CONSTAT_VALIDE])).json()
    r = client.post(f"/api/audits/{e['id']}/decisions", json={"decisions": [
        {"ligne": e["constats"][0]["ligne"], "champ": "critere", "action": "ignorer"}]})
    assert r.status_code == 400
