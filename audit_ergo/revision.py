"""Le rapport de synthèse après sa rédaction : corrections du designer, propositions de l'IA à accepter ou refuser,
et mise à jour d'une version précédente avec l'analyse refaite.

Corrections : tout passage rédigé se corrige (textes, listes, titres et intertitres, informations de la page de
titre, impact, effort, horizon) ; chantiers, quick wins et suites s'ajoutent, se suppriment et se réordonnent.
Un passage corrigé est « figé » : une mise à jour le reprend tel quel.

Mise à jour : au lieu de repartir de zéro après une nouvelle analyse (ou un nouvel audit du même produit), le
rapport part d'une version précédente (celle de l'application, ou un rapport exporté en HTML ou en Word, qui en
embarque le contenu). Les constats sont retrouvés par leur texte et leur écran ; les nouveaux sont rattachés aux
thématiques. Avec l'IA, chaque passage qu'elle réécrit devient une proposition : le designer l'accepte, ou la
refuse et retrouve son texte, qui devient figé (le refus est ainsi pris en compte aux mises à jour suivantes).
Sans IA, les textes de la version précédente sont repris et les nouveaux constats regroupés par catégorie.
"""
import json
import re
import zipfile
from datetime import date
from io import BytesIO

from .cache import CacheSuggestions
from .rapport import (EFFORTS, HORIZONS, IMPACTS, L, Chantier, QuickWin, Rapport, Suite, Theme, _interroger, _txt,
                      _trier_themes, completer_sans_ia, faits, interpreter_synthese, interpreter_themes,
                      requete_synthese, requete_themes, themes_sans_ia)
from .suggestion import DEFAUT, ErreurSuggestion

FORMAT, VERSION = "audit-ergo-rapport", 1
NOUVEAU = "__nouveau__"  # marque d'une partie ajoutée par l'IA lors d'une mise à jour (à accepter ou refuser)
ESPACE_XML = "urn:audit-ergo:rapport"

TEXTES = {"resume", "maturite_justification", "impact"}
LISTES = {"points_forts", "faiblesses", "recurrents", "demarche"}
CHAMPS_RAPPORT = [*sorted(TEXTES), *sorted(LISTES), "maturite"]
CHAMPS = {  # champ: type ; « choix » : valeurs permises
    "themes": {"titre": str, "description": str, "pourquoi": str, "consequences": str},
    "recommandations": {"titre": str, "objectif": str, "importance": str, "benefices": str,
                        "problemes_resolus": str, "impact": IMPACTS, "effort": ["", *EFFORTS], "pistes": list,
                        "themes": "indices"},
    "quick_wins": {"titre": str, "description": str, "valeur": str},
    "suites": {"titre": str, "description": str, "horizon": HORIZONS},
}
AJOUTABLES = {"recommandations": lambda: Chantier(titre="", impact="moyen"), "quick_wins": lambda: QuickWin(titre=""),
              "suites": lambda: Suite(titre="", horizon="moyen")}
CONTEXTE = ["produit", "version_produit", "client", "cible", "plateforme", "parcours", "designer", "date"]


def _norm(v):
    if isinstance(v, list):
        return [_norm(x) for x in v]
    return re.sub(r"\s+", " ", str(v if v is not None else "")).strip().lower()


def _vide(v):
    return v is None or v == "" or v == []


# --- Corrections du designer ---------------------------------------------------------------------------------

def _partie(r, chemin):
    """(objet, champ) désigné par un chemin : « resume », « themes.0.description »…"""
    parties = chemin.split(".")
    if len(parties) == 1 and parties[0] in CHAMPS_RAPPORT:
        return r, parties[0]
    if len(parties) == 3 and parties[0] in CHAMPS and parties[1].isdigit() and parties[2] in CHAMPS[parties[0]]:
        liste = getattr(r, parties[0])
        if int(parties[1]) < len(liste):
            return liste[int(parties[1])], parties[2]
    raise ValueError(f"Modification refusée : {chemin}")


def _element(r, chemin):
    parties = chemin.split(".")
    if len(parties) == 2 and parties[0] in AJOUTABLES and parties[1].isdigit():
        liste = getattr(r, parties[0])
        if int(parties[1]) < len(liste):
            return liste, int(parties[1])
    raise ValueError(f"Modification refusée : {chemin}")


def _valeur(r, liste, champ, valeur):
    """Valeur contrôlée et nettoyée, ou ValueError."""
    genre = CHAMPS.get(liste, {}).get(champ) if liste else (
        str if champ in TEXTES else list if champ in LISTES else "maturite")
    if genre is str and isinstance(valeur, str):
        return valeur.strip()
    if genre is list and isinstance(valeur, list):
        return [str(v).strip() for v in valeur if str(v).strip()]
    if genre == "maturite" and valeur in (1, 2, 3, 4, 5):
        return valeur
    if isinstance(genre, list) and valeur in genre:
        return valeur
    if genre == "indices" and isinstance(valeur, list):
        try:
            indices = list(dict.fromkeys(int(v) for v in valeur))
        except (TypeError, ValueError):
            raise ValueError("Thématiques inconnues.") from None
        if all(0 <= i < len(r.themes) for i in indices):
            return [r.themes[i] for i in indices]
    raise ValueError(f"Valeur refusée pour {champ}.")


def modifier(r, chemin, valeur):
    """Le designer corrige un passage : texte, liste, niveau de maturité, titre (« libelles.s1 ») ou information
    de la page de titre (« contexte.produit »). Le passage devient figé ; une proposition de l'IA en cours sur ce
    passage est close (la correction du designer l'emporte)."""
    parties = chemin.split(".")
    if len(parties) == 2 and parties[0] == "libelles" and parties[1] in L and isinstance(valeur, str):
        if valeur.strip():
            r.libelles_perso[parties[1]] = valeur.strip()
        else:  # vide : retour au libellé d'origine
            r.libelles_perso.pop(parties[1], None)
    elif len(parties) == 2 and parties[0] == "contexte" and parties[1] in CONTEXTE and isinstance(valeur, str):
        r.contexte_perso[parties[1]] = valeur.strip()
    else:
        objet, champ = _partie(r, chemin)
        setattr(objet, champ, _valeur(r, parties[0] if len(parties) == 3 else None, champ, valeur))
        objet.figes.add(champ)
        objet.precedents.pop(champ, None)
    r.modifie = True


def ajouter(r, liste, titre=""):
    """Ajoute un chantier, un quick win ou une suite, rédigé par le designer (donc figé)."""
    if liste not in AJOUTABLES:
        raise ValueError(f"Ajout refusé : {liste}")
    element = AJOUTABLES[liste]()
    element.titre = _txt(titre)
    element.figes = set(CHAMPS[liste])
    getattr(r, liste).append(element)
    r.modifie = True
    return len(getattr(r, liste)) - 1


def supprimer(r, chemin):
    """Supprime une partie ; son titre est retenu pour qu'une mise à jour par l'IA ne la repropose pas."""
    liste, i = _element(r, chemin)
    element = liste.pop(i)
    if element.titre and _norm(element.titre) not in map(_norm, r.supprimes):
        r.supprimes.append(element.titre)
    r.modifie = True


def deplacer(r, chemin, sens):
    liste, i = _element(r, chemin)
    j = i + (1 if sens > 0 else -1)
    if 0 <= j < len(liste):
        liste[i], liste[j] = liste[j], liste[i]
        r.modifie = True


def accepter(r, chemin):
    """Garde la version de l'IA (proposition close)."""
    if chemin.count(".") == 1:
        liste, i = _element(r, chemin)
        liste[i].precedents.pop(NOUVEAU, None)
        return
    objet, champ = _partie(r, chemin)
    objet.precedents.pop(champ, None)


def refuser(r, chemin):
    """Revient au texte d'avant la mise à jour (ou retire la partie ajoutée par l'IA) ; ce texte devient figé."""
    if chemin.count(".") == 1:
        supprimer(r, chemin)
        return
    objet, champ = _partie(r, chemin)
    if champ in objet.precedents:
        setattr(objet, champ, objet.precedents.pop(champ))
        objet.figes.add(champ)
        r.modifie = True


def _parties(r):
    yield None, None, r
    for liste in CHAMPS:
        for i, element in enumerate(getattr(r, liste)):
            yield liste, i, element


def tout_accepter(r):
    for _, _, objet in _parties(r):
        objet.precedents.clear()


def propositions(r):
    """{chemin: texte d'avant} des passages réécrits par l'IA, et chemins des parties qu'elle a ajoutées."""
    anciens, nouveaux = {}, []
    for liste, i, objet in _parties(r):
        for champ, avant in objet.precedents.items():
            if champ == NOUVEAU:
                nouveaux.append(f"{liste}.{i}")
            elif liste is None:
                anciens[champ] = avant
            else:
                anciens[f"{liste}.{i}.{champ}"] = [th.titre for th in avant] if champ == "themes" else avant
    return anciens, nouveaux


# --- Contenu portable (embarqué dans les exports HTML et Word) -----------------------------------------------

def _constat(p):
    return {"ref": p.ref, "ecran": p.ecran, "constat": p.constat}


def contenu(r):
    """Contenu rédigé du rapport, sans les faits : ce qu'il faut pour le mettre à jour plus tard."""
    def figes(o):
        return sorted(o.figes)
    return {
        "format": FORMAT, "version": VERSION, "langue": r.langue, "date": date.today().isoformat(), "ia": r.ia,
        "produit": _txt(r.contexte.get("produit")),
        **{c: getattr(r, c) for c in CHAMPS_RAPPORT}, "figes": figes(r),
        "libelles_perso": r.libelles_perso, "contexte_perso": r.contexte_perso, "supprimes": r.supprimes,
        "themes": [{"titre": t.titre, "description": t.description, "pourquoi": t.pourquoi,
                    "consequences": t.consequences, "figes": figes(t), "constats": [_constat(p) for p in t.problemes]}
                   for t in r.themes],
        "recommandations": [{"titre": c.titre, "objectif": c.objectif, "importance": c.importance,
                             "benefices": c.benefices, "problemes_resolus": c.problemes_resolus, "impact": c.impact,
                             "effort": c.effort, "pistes": c.pistes, "figes": figes(c),
                             "themes": [r.themes.index(t) for t in c.themes if t in r.themes]}
                            for c in r.recommandations],
        "quick_wins": [{"titre": q.titre, "description": q.description, "valeur": q.valeur, "figes": figes(q),
                        "constats": [_constat(p) for p in q.problemes]} for q in r.quick_wins],
        "quick_wins_candidats": r.quick_wins_candidats,
        "suites": [{"titre": s.titre, "horizon": s.horizon, "description": s.description, "figes": figes(s)}
                   for s in r.suites],
    }


def contenu_json(r):
    """JSON du contenu, sans « < » : il peut être placé tel quel dans une balise <script> d'une page HTML."""
    return json.dumps(contenu(r), ensure_ascii=False).replace("<", "\\u003c")


def ecrire_dans_docx(document, r):
    """Embarque le contenu dans le document Word (partie XML personnalisée, invisible dans le texte)."""
    from docx.opc.constants import RELATIONSHIP_TYPE as RT
    from docx.opc.packuri import PackURI
    from docx.opc.part import Part
    from xml.sax.saxutils import escape

    xml = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<rapport xmlns="{ESPACE_XML}">'
           f"{escape(contenu_json(r))}</rapport>").encode("utf-8")
    paquet = document.part.package
    n = int(paquet.next_partname("/customXml/item%d.xml").idx)
    partie = Part(PackURI(f"/customXml/item{n}.xml"), "application/xml", xml, paquet)
    proprietes = Part(PackURI(f"/customXml/itemProps{n}.xml"),
                      "application/vnd.openxmlformats-officedocument.customXmlProperties+xml",
                      b'<?xml version="1.0" encoding="UTF-8" standalone="no"?>\n<ds:datastoreItem '
                      b'ds:itemID="{6B1E3C1A-4F7D-4C1B-9E55-8A9F0D3C2B71}" xmlns:ds="http://schemas.openxmlformats'
                      b'.org/officeDocument/2006/customXml"><ds:schemaRefs/></ds:datastoreItem>',
                      paquet)
    partie.relate_to(proprietes, RT.CUSTOM_XML_PROPS)
    document.part.relate_to(partie, RT.CUSTOM_XML)


class ContenuIllisible(ValueError):
    pass


def lire_contenu(nom, octets):
    """Contenu d'un rapport exporté par l'application (HTML, Word ou JSON). ContenuIllisible sinon."""
    nom = (nom or "").lower()
    texte = None
    try:
        if nom.endswith(".docx") or octets[:2] == b"PK":
            with zipfile.ZipFile(BytesIO(octets)) as z:
                for n in z.namelist():
                    if n.startswith("customXml/item") and not n.startswith("customXml/itemProps"):
                        xml = z.read(n).decode("utf-8", "replace")
                        if ESPACE_XML in xml:
                            from xml.etree import ElementTree
                            texte = ElementTree.fromstring(xml).text
                            break
        else:
            page = octets.decode("utf-8", "replace")
            m = re.search(r'<script[^>]*id="audit-ergo-rapport"[^>]*>(.*?)</script>', page, re.S)
            texte = m.group(1) if m else page if nom.endswith(".json") else None
        d = json.loads(texte) if texte else None
    except (zipfile.BadZipFile, ValueError, KeyError) as e:
        raise ContenuIllisible(str(e)) from e
    if not isinstance(d, dict) or d.get("format") != FORMAT:
        raise ContenuIllisible("Ce fichier n'est pas un rapport exporté par AuditErgo (version 1.5 ou plus récente).")
    return d


# --- Mise à jour d'une version précédente ----------------------------------------------------------------------

def _retrouver(f):
    """Retrouve un constat de la version précédente dans l'audit actuel : même texte et même écran, sinon même
    texte, sinon même identifiant (ID du fichier, pas un simple numéro de ligne)."""
    par_texte_ecran, par_texte, par_ref = {}, {}, {}
    for p in f.problemes:
        par_texte_ecran.setdefault((_norm(p.constat), _norm(p.ecran)), p)
        par_texte.setdefault(_norm(p.constat), p)
        if not p.ref.startswith("#"):
            par_ref.setdefault(p.ref, p)

    def trouver(d):
        if not isinstance(d, dict):
            return None
        return (par_texte_ecran.get((_norm(d.get("constat")), _norm(d.get("ecran"))))
                or par_texte.get(_norm(d.get("constat"))) or par_ref.get(str(d.get("ref") or "")))
    return trouver


def _texte(v):
    return _txt(v) if isinstance(v, str) else ""


def _liste(v):
    return [_txt(x) for x in v if _txt(x)] if isinstance(v, list) else []


def _figes(d, permis):
    return {c for c in d.get("figes") or [] if c in permis}


def depuis_contenu(d, f, langue):
    """Version précédente (contenu exporté) appliquée à l'audit actuel : (rapport, thématiques résolues)."""
    trouver = _retrouver(f)
    r = Rapport(faits=f, langue=langue, themes=[])
    for c in TEXTES:
        setattr(r, c, _texte(d.get(c)))
    for c in LISTES:
        setattr(r, c, _liste(d.get(c)))
    r.maturite = d.get("maturite") if d.get("maturite") in (1, 2, 3, 4, 5) else f.maturite_indicative
    r.figes = _figes(d, CHAMPS_RAPPORT)
    r.libelles_perso = {k: _txt(v) for k, v in (d.get("libelles_perso") or {}).items() if k in L and _txt(v)}
    r.contexte_perso = {k: _txt(v) for k, v in (d.get("contexte_perso") or {}).items() if k in CONTEXTE}
    r.supprimes = _liste(d.get("supprimes"))
    r.ia = bool(d.get("ia"))

    pris, resolus, anciens = set(), [], []  # anciens[i] : thématique i de la version précédente, ou None
    for t in d.get("themes") or []:
        if not isinstance(t, dict) or not _texte(t.get("titre")):
            anciens.append(None)
            continue
        probs = []
        for x in t.get("constats") or []:
            p = trouver(x)
            if p is not None and p.cle not in pris:
                pris.add(p.cle)
                probs.append(p)
        if not probs:  # tous ses constats ont disparu : problèmes corrigés
            resolus.append(_texte(t["titre"]))
            anciens.append(None)
            continue
        theme = Theme(titre=_texte(t["titre"]), problemes=probs, description=_texte(t.get("description")),
                      pourquoi=_texte(t.get("pourquoi")), consequences=_texte(t.get("consequences")),
                      figes=_figes(t, CHAMPS["themes"]))
        anciens.append(theme)
        r.themes.append(theme)

    for c in d.get("recommandations") or []:
        if isinstance(c, dict) and _texte(c.get("titre")):
            themes = [anciens[i] for i in c.get("themes") or [] if isinstance(i, int) and 0 <= i < len(anciens)
                      and anciens[i] is not None]
            r.recommandations.append(Chantier(
                titre=_texte(c["titre"]), objectif=_texte(c.get("objectif")), importance=_texte(c.get("importance")),
                benefices=_texte(c.get("benefices")), problemes_resolus=_texte(c.get("problemes_resolus")),
                themes=themes, impact=c.get("impact") if c.get("impact") in IMPACTS else "moyen",
                effort=c.get("effort") if c.get("effort") in EFFORTS else "", pistes=_liste(c.get("pistes")),
                figes=_figes(c, CHAMPS["recommandations"])))
    for q in d.get("quick_wins") or []:
        if isinstance(q, dict) and _texte(q.get("titre")):
            probs = [p for p in map(trouver, q.get("constats") or []) if p is not None]
            if probs or not q.get("constats"):  # quick win dont tous les constats ont disparu : déjà fait
                r.quick_wins.append(QuickWin(titre=_texte(q["titre"]), description=_texte(q.get("description")),
                                             valeur=_texte(q.get("valeur")), problemes=list({p.cle: p for p in probs}.values()),
                                             figes=_figes(q, CHAMPS["quick_wins"])))
    r.quick_wins_candidats = bool(d.get("quick_wins_candidats")) and bool(r.quick_wins)
    for s in d.get("suites") or []:
        if isinstance(s, dict) and _texte(s.get("titre")):
            r.suites.append(Suite(titre=_texte(s["titre"]), description=_texte(s.get("description")),
                                  horizon=s.get("horizon") if s.get("horizon") in HORIZONS else "moyen",
                                  figes=_figes(s, CHAMPS["suites"])))
    return r, resolus


def _reconcilier(ancien, nouveau, champs):
    """Passage par passage : le texte figé de la version précédente est repris ; un texte que l'IA a réécrit
    devient une proposition (l'ancien est gardé pour pouvoir y revenir)."""
    for champ in champs:
        avant, apres = getattr(ancien, champ), getattr(nouveau, champ)
        if champ in ancien.figes:
            setattr(nouveau, champ, avant)
            nouveau.figes.add(champ)
        elif champ == "themes":
            continue  # thématiques traitées : recalculées, pas une proposition à relire
        elif not _vide(avant) and _norm(avant) != _norm(apres):
            nouveau.precedents[champ] = avant


def _appariement(anciens, nouveaux, score):
    """{id(nouveau): ancien} : chaque ancien élément associé au plus à un nouveau, meilleur score d'abord."""
    paires = sorted(((score(a, n), i, j) for i, a in enumerate(anciens) for j, n in enumerate(nouveaux)),
                    key=lambda x: -x[0])
    pris_a, pris_n, resultat = set(), set(), {}
    for s, i, j in paires:
        if s > 0 and i not in pris_a and j not in pris_n:
            pris_a.add(i)
            pris_n.add(j)
            resultat[id(nouveaux[j])] = anciens[i]
    return resultat


def _meme_titre(a, b):
    return 10 if _norm(a.titre) == _norm(b.titre) else 0


def _bloc(etiquette, texte, fige):
    return f"  {etiquette}{' [VALIDÉ]' if fige else ''} : {texte or '—'}"


CONSIGNE_MAJ_THEMES = """MISE À JOUR D'UN RAPPORT EXISTANT. Une version précédente du rapport existe ; l'audit a été \
refait depuis. Pars de ses thématiques (données en fin de message) : garde leurs titres et leur regroupement, \
rattache-leur les constats actuels (y compris les nouveaux), et ne crée une thématique que si aucune ne convient. \
Reprends les textes tels quels s'ils restent justes ; ne les modifie que pour tenir compte des constats ajoutés, \
retirés ou modifiés. Les textes marqués [VALIDÉ] ont été validés par le designer : reprends-les mot pour mot."""

CONSIGNE_MAJ_SYNTHESE = """MISE À JOUR D'UN RAPPORT EXISTANT. La version précédente de la synthèse est donnée en fin \
de message : mets-la à jour plutôt que de la réécrire. Garde ce qui reste juste, mot pour mot ; corrige ce que \
l'audit actuel contredit (chiffres, problèmes corrigés, nouveaux problèmes). Les passages marqués [VALIDÉ] ont été \
validés par le designer : reprends-les mot pour mot. Ne repropose aucune partie supprimée par le designer."""


def _donnees_themes(base, cle_de, resolus):
    lignes = ["Thématiques de la version précédente (à reprendre et mettre à jour) :"]
    for i, t in enumerate(base.themes, 1):
        lignes.append(f"Ancienne thématique {i} – {t.titre}{' [VALIDÉ]' if 'titre' in t.figes else ''} : "
                      f"constats {', '.join(cle_de(p) for p in t.problemes)}")
        for champ, etiquette in (("description", "description"), ("pourquoi", "pourquoi"),
                                 ("consequences", "conséquences")):
            lignes.append(_bloc(etiquette, getattr(t, champ), champ in t.figes))
    if resolus:
        lignes.append("Thématiques de la version précédente dont tous les constats ont disparu (problèmes "
                      "corrigés) : " + " ; ".join(resolus))
    return "\n".join(lignes)


def _donnees_synthese(base, themes, resolus):
    def t_de(th):
        return f"T{themes.index(th) + 1}" if th in themes else None
    f = base.figes
    lignes = ["Version précédente de la synthèse :",
              _bloc("résumé", base.resume, "resume" in f),
              _bloc("maturité", f"{base.maturite} – {base.maturite_justification}", "maturite" in f),
              _bloc("points forts", " | ".join(base.points_forts), "points_forts" in f),
              _bloc("faiblesses", " | ".join(base.faiblesses), "faiblesses" in f),
              _bloc("problèmes récurrents", " | ".join(base.recurrents), "recurrents" in f),
              _bloc("impact", base.impact, "impact" in f),
              "Recommandations précédentes :"]
    for c in base.recommandations:
        cles = ", ".join(k for k in map(t_de, c.themes) if k)
        lignes.append(f"- {c.titre}{' [VALIDÉ]' if 'titre' in c.figes else ''} (thématiques {cles or '—'} ; impact "
                      f"{c.impact} ; effort {c.effort or '?'}) : objectif : {c.objectif} | importance : "
                      f"{c.importance} | bénéfices : {c.benefices} | problèmes résolus : {c.problemes_resolus}")
    lignes.append("Quick wins précédents :")
    lignes += [f"- {q.titre}{' [VALIDÉ]' if 'titre' in q.figes else ''} ({', '.join(p.cle for p in q.problemes) or '—'})"
               f" : {q.description} | valeur : {q.valeur}" for q in base.quick_wins]
    lignes.append("Suites précédentes :")
    lignes += [f"- {s.titre} ({s.horizon}) : {s.description}" for s in base.suites]
    lignes.append(_bloc("démarche d'amélioration continue", " | ".join(base.demarche), "demarche" in f))
    if base.supprimes:
        lignes.append("Parties supprimées par le designer (ne pas reproposer) : " + " ; ".join(base.supprimes))
    if resolus:
        lignes.append("Thématiques dont les problèmes ont été corrigés depuis : " + " ; ".join(resolus))
    return "\n".join(lignes)


def _reprendre(base, r):
    """Ce que la version précédente garde quoi qu'il arrive : réglages du designer."""
    r.libelles_perso, r.contexte_perso = dict(base.libelles_perso), dict(base.contexte_perso)
    r.supprimes = list(base.supprimes)


def _sans_ia(base, f, ref, langue):
    """Mise à jour sans IA : textes de la version précédente repris, nouveaux constats regroupés par catégorie."""
    pris = {p.cle for t in base.themes for p in t.problemes}
    nouveaux = [p for p in f.problemes if p.cle not in pris]
    if nouveaux:
        sous_faits = type(f)(contexte=f.contexte, problemes=nouveaux, points_forts=[], gravites={}, ecrans=[],
                             version_referentiel=f.version_referentiel)
        base.themes.extend(themes_sans_ia(sous_faits, ref, langue))
    base.themes = _trier_themes(base.themes)
    base.ia = False
    return base


def mettre_a_jour(audit, ref, precedent, client=None, langue=None, cache=DEFAUT, forcer=False, progression=None):
    """Rapport de l'audit actuel à partir d'une version précédente (`precedent` : contenu exporté, voir `contenu`)."""
    langue = langue or precedent.get("langue") or audit.langue
    f = faits(audit, ref)
    base, resolus = depuis_contenu(precedent, f, langue)
    cache = CacheSuggestions.defaut() if cache is DEFAUT else cache
    r, liens = None, []  # liens : thématiques des chantiers, rétablies si la synthèse échoue
    if client is not None and f.problemes:
        try:
            if progression:
                progression(0, 2)
            precedent_themes = (CONSIGNE_MAJ_THEMES, _donnees_themes(base, lambda p: p.cle, resolus))
            themes = _interroger(client, requete_themes(f, ref, langue, precedent_themes),
                                 lambda d: interpreter_themes(f, d, langue), cache, forcer, "rapport-themes")
            paires = _appariement(base.themes, themes, lambda a, n: (
                len({p.cle for p in a.problemes} & {p.cle for p in n.problemes}) + _meme_titre(a, n)))
            for t in themes:
                if id(t) in paires:
                    _reconcilier(paires[id(t)], t, CHAMPS["themes"])
            themes = _trier_themes(themes)
            if progression:
                progression(1, 2)
            # Thématiques de la version précédente → nouvelles, pour relier ses chantiers
            vers = {id(a): t for t in themes for a in [paires.get(id(t))] if a is not None}
            liens = [(c, c.themes) for c in base.recommandations]
            for c in base.recommandations:
                c.themes = [vers[id(t)] for t in c.themes if id(t) in vers]
            precedent_synthese = (CONSIGNE_MAJ_SYNTHESE, _donnees_synthese(base, themes, resolus))
            r = _interroger(client, requete_synthese(f, themes, ref, langue, precedent_synthese),
                            lambda d: interpreter_synthese(Rapport(faits=f, langue=langue, themes=themes), d),
                            cache, forcer, "rapport-synthese")
            r.ia = True
            _reconcilier(base, r, CHAMPS_RAPPORT)
            _fusionner(base, r)
            if progression:
                progression(2, 2)
        except ErreurSuggestion as e:
            base.erreur = str(e)
            for c, themes_avant in liens:
                c.themes = themes_avant
            r = None
    if r is None:
        erreur = base.erreur
        r = _sans_ia(base, f, ref, langue)
        r.erreur = erreur
    _reprendre(base, r)
    r.mise_a_jour = _txt(precedent.get("date")) or date.today().isoformat()
    r.modifie = False
    return completer_sans_ia(r, ref)


def _fusionner(base, r):
    """Chantiers, quick wins et suites : appariés à ceux de la version précédente (même titre, sinon mêmes
    thématiques ou mêmes constats) ; ceux que le designer a écrits ou validés sont gardés ; ceux qu'il a
    supprimés ne reviennent pas ; ceux que l'IA ajoute sont des propositions à accepter ou refuser."""
    def score_chantier(a, n):
        commun = {id(t) for t in a.themes} & {id(t) for t in n.themes}
        return _meme_titre(a, n) + (2 if commun and len(commun) == len(a.themes) == len(n.themes) else 0)

    def score_qw(a, n):
        return _meme_titre(a, n) + len({p.cle for p in a.problemes} & {p.cle for p in n.problemes})

    for liste, score in (("recommandations", score_chantier), ("quick_wins", score_qw), ("suites", _meme_titre)):
        anciens, nouveaux = getattr(base, liste), getattr(r, liste)
        supprimes = set(map(_norm, base.supprimes))
        nouveaux[:] = [n for n in nouveaux if _norm(n.titre) not in supprimes]
        paires = _appariement(anciens, nouveaux, score)
        for n in nouveaux:
            if id(n) in paires:
                _reconcilier(paires[id(n)], n, CHAMPS[liste])
            elif anciens:  # partie nouvelle par rapport à la version précédente
                n.precedents[NOUVEAU] = True
        apparies = {id(a) for a in paires.values()}
        # Parties écrites ou validées par le designer, que l'IA n'a pas reprises : gardées telles quelles
        nouveaux.extend(a for a in anciens if id(a) not in apparies and a.figes)
