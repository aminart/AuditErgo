"""Complétion d'un audit : remplit les cellules vides avec les propositions de l'IA.

Règle d'or : une cellule remplie par le designer n'est JAMAIS modifiée. Ses choix sont évalués à part
(colonnes « IA : … » et commentaires) ; seules les cellules vides reçoivent une proposition, signalée
comme « à valider ».

Les valeurs écrites dans les cellules suivent la langue du fichier (pour rester cohérentes avec ses listes
déroulantes) ; les explications suivent la langue choisie dans l'application.
"""
from .i18n import TYPES, TYPES_RECO, ajouter, libelle_gravite, lire_gravite, lire_type, t
from .suggestion import ErreurSuggestion

IA, AUTO = "ia", "auto"  # origine d'une valeur : proposée par l'IA, ou déduite sans IA
VALIDE = "valide"  # proposition relue dans l'application : validée telle quelle ou corrigée par le designer
# Champs remplis seulement si le fichier a déjà la colonne (on n'ajoute pas ces colonnes à un fichier libre)
SI_COLONNE = {"type", "type_reco"}

ajouter({
    "compl.reprise": {"fr": "Décision du designer conservée lors de la réanalyse.",
                      "en": "Designer's decision kept when the audit was re-analysed."},
    "compl.adopte": {"fr": "Avis de l'IA adopté par le designer (sa saisie précédente : {avant}).",
                     "en": "AI opinion adopted by the designer (previous entry: {avant})."},
    "compl.type": {"fr": "Type par défaut : un constat sans type est considéré comme un problème.",
                   "en": "Default type: a finding without a type is considered an issue."},
    "compl.categorie_designer": {"fr": "Catégorie déduite du critère choisi.",
                                 "en": "Criteria deduced from the chosen sub-criterion."},
    "compl.critere": {"fr": "Critère proposé par l'IA (confiance {confiance}) : {justification}",
                      "en": "Sub-criterion proposed by the AI ({confiance} confidence): {justification}"},
    "compl.categorie": {"fr": "Catégorie du critère proposé par l'IA.", "en": "Criteria of the AI's sub-criterion."},
    "compl.regle": {"fr": "Règle de départage appliquée par l'IA.", "en": "Tie-break rule applied by the AI."},
    "compl.secondaires": {"fr": "Critères secondaires proposés par l'IA.", "en": "Secondary criteria proposed by the AI."},
    "compl.justification": {"fr": "Justification rédigée par l'IA.", "en": "Justification written by the AI."},
    "compl.gravite": {"fr": "Gravité proposée par l'IA : {justification}", "en": "Severity proposed by the AI: {justification}"},
    "compl.recommandation": {"fr": "Recommandation rédigée par l'IA.", "en": "Recommendation written by the AI."},
    "compl.type_reco": {"fr": "Type de recommandation proposé par l'IA.", "en": "Type of recommendation proposed by the AI."},
})


def _vide(valeur):
    return valeur is None or str(valeur).strip() == ""


def completer(audit, ia, ref, langue="fr"):
    """Remplit, dans `audit`, les champs vides à partir des suggestions `ia` ({ligne: Suggestion | erreur}).

    Renvoie {ligne: {champ: (valeur, origine, explication)}} et l'enregistre dans `audit.completions`.
    Les colonnes absentes du fichier (ex. pas de colonne Recommandation) sont ajoutées à `audit.colonnes`
    avec la valeur None : l'export les crée.
    """
    lf = audit.langue  # langue des valeurs écrites dans le fichier
    completions = {}
    for c in audit.constats:
        if _vide(c["constat"]):
            continue
        ajouts = {}

        def remplir(champ, valeur, origine, explication):
            if champ in SI_COLONNE and champ not in audit.colonnes:
                return
            if _vide(c[champ]) and not _vide(valeur):
                ajouts[champ] = (valeur, origine, explication)
                c.valeurs[champ] = valeur

        remplir("type", TYPES["probleme"][lf], AUTO, t("compl.type", langue))
        est_probleme = lire_type(c["type"]) != "point_fort"

        critere_designer = ref.trouver_critere(c["critere"])
        if critere_designer:  # catégorie déduite du critère choisi par le designer : pas besoin de l'IA
            remplir("categorie", ref.libelle_categorie(ref.criteres[critere_designer]["categorie"], lf), AUTO,
                    t("compl.categorie_designer", langue))

        res = ia.get(c.ligne)
        if res is not None and not isinstance(res, ErreurSuggestion):
            if not critere_designer and _vide(c["critere"]):
                remplir("critere", ref.libelle_critere(res.code, lf), IA,
                        t("compl.critere", langue, confiance=t(f"confiance.{res.confiance}", langue),
                          justification=res.justification))
                remplir("categorie", ref.libelle_categorie(ref.criteres[res.code]["categorie"], lf), IA,
                        t("compl.categorie", langue))
                if res.regle != "aucune":
                    remplir("regle", res.regle, IA, t("compl.regle", langue))
                if res.secondaires:
                    remplir("secondaires", " ; ".join(x["code"] for x in res.secondaires), IA,
                            t("compl.secondaires", langue))
            # Justification : seulement pour un critère proposé par l'IA ou un critère du designer qu'elle
            # confirme ; jamais pour un critère qu'elle juge à revoir
            if "critere" in ajouts or (critere_designer and res.verdict == "confirme"
                                       and critere_designer == res.code):
                remplir("justification", res.justification_critere, IA, t("compl.justification", langue))
            if est_probleme and res.gravite is not None:
                remplir("gravite", libelle_gravite(res.gravite, lf), IA,
                        t("compl.gravite", langue, justification=res.justification_gravite))
            if est_probleme and res.reco_proposee:
                remplir("recommandation", res.reco_proposee, IA, t("compl.recommandation", langue))
            if est_probleme and res.type_reco:
                remplir("type_reco", TYPES_RECO[res.type_reco][lf], IA, t("compl.type_reco", langue))

        for champ in ajouts:
            audit.colonnes.setdefault(champ, None)
        if ajouts:
            completions[c.ligne] = ajouts
    audit.completions = completions
    return completions


# Champs mis en cohérence avec le critère quand le designer adopte celui de l'IA
LIES = {"critere": ["categorie", "regle"]}


def _remplacements(audit):
    if not hasattr(audit, "remplacements"):  # audit enregistré par une version précédente
        audit.remplacements = {}
    return audit.remplacements


def _restaurer(audit, constat, champ, valeur, completion):
    constat.valeurs[champ] = valeur
    ajouts = audit.completions.setdefault(constat.ligne, {})
    if completion is None:
        ajouts.pop(champ, None)
    else:
        ajouts[champ] = completion
    if not ajouts:
        del audit.completions[constat.ligne]


def adopter(audit, ligne, valeurs, explication):
    """Le designer adopte l'avis de l'IA à la place de sa saisie : `valeurs` ({champ: valeur}) remplace les
    cellules, même remplies par lui (c'est sa décision, pas celle de l'IA). La valeur précédente est gardée :
    « refuser » ce champ y revient. Les cellules adoptées sont des valeurs validées, sans marque « à valider »."""
    constat = next(c for c in audit.constats if c.ligne == ligne)
    remplaces = _remplacements(audit).setdefault(ligne, {})
    ajouts = audit.completions.setdefault(ligne, {})
    for champ, valeur in valeurs.items():
        if champ not in remplaces:
            remplaces[champ] = (constat.valeurs.get(champ), ajouts.get(champ))
        ajouts[champ] = (valeur, VALIDE, explication)
        constat.valeurs[champ] = valeur
        audit.colonnes.setdefault(champ, None)


def decider(audit, ligne, champ, action, valeur=None):
    """Décision du designer sur une cellule complétée : « valider » (la proposition est gardée), « modifier »
    (remplacée par `valeur`) ou « refuser » (la cellule redevient vide, comme dans le fichier d'origine).

    Une cellule validée ou modifiée n'est plus signalée « à valider » dans le fichier exporté.
    """
    ajouts = audit.completions.get(ligne, {})
    if champ not in ajouts:
        raise KeyError(f"Aucune proposition pour la ligne {ligne}, champ {champ}.")
    constat = next(c for c in audit.constats if c.ligne == ligne)
    actuelle, _, explication = ajouts[champ]
    remplaces = _remplacements(audit).get(ligne, {})
    if action == "refuser" and champ in remplaces:  # avis de l'IA adopté : retour à la saisie du designer
        for lie in [champ] + LIES.get(champ, []):
            if lie in remplaces:
                _restaurer(audit, constat, lie, *remplaces.pop(lie))
        if not remplaces:
            del audit.remplacements[ligne]
        return
    if action == "refuser":
        del ajouts[champ]
        constat.valeurs[champ] = None
        if not ajouts:
            del audit.completions[ligne]
    elif action in ("valider", "modifier"):
        nouvelle = actuelle if action == "valider" else valeur
        if _vide(nouvelle):
            return decider(audit, ligne, champ, "refuser")
        ajouts[champ] = (nouvelle, VALIDE, explication)
        constat.valeurs[champ] = nouvelle
    else:
        raise ValueError(f"Action inconnue : {action}")


# --- Décisions mémorisées d'une analyse à l'autre ----------------------------------------------------------
#
# Une nouvelle analyse (ou une nouvelle version du fichier) relit l'audit depuis le fichier : sans mémoire, les
# propositions refusées reviendraient et les validations seraient perdues. Les décisions du designer sont donc
# gardées à part, par constat (reconnu à son texte et à son écran, pas à sa ligne, qui peut changer d'une
# version à l'autre) : {cle_constat: {champ: {"valeur": ..., "adopte": {champ: valeur}, "refuses": [...]}}}.
#   - « valeur » : proposition validée ou corrigée, remise dans la cellule si l'IA la remplit de nouveau ;
#   - « adopte » : avis de l'IA adopté à la place de la saisie, adopté de nouveau ;
#   - « refuses » : propositions refusées (ou avis ignorés) : signalées à l'IA, jamais reproposées.

ECARTS = ("critere", "recommandation", "gravite")  # avis de l'IA qui peuvent différer de la saisie du designer


def cle_constat(c):
    texte = lambda v: " ".join(str(v or "").split()).lower()  # noqa: E731
    return f"{texte(c['ecran'])}\x1f{texte(c['constat'])}"


def meme_valeur(champ, a, b, ref=None):
    """Deux valeurs d'un champ désignent-elles la même chose ? (« GUI-03 » et son libellé, « 3 » et « Élevée »…)"""
    if champ == "critere" and ref is not None:
        ca, cb = ref.trouver_critere(a), ref.trouver_critere(b)
        if ca or cb:
            return ca == cb
    if champ == "gravite":
        ga, gb = lire_gravite(a), lire_gravite(b)
        if ga or gb:
            return ga == gb
    return " ".join(str(a or "").split()).lower() == " ".join(str(b or "").split()).lower()


def avis_ia(r, champ):
    """Valeur que l'IA défend pour un champ (son critère, sa recommandation, sa gravité), ou None."""
    if r is None or isinstance(r, ErreurSuggestion):
        return None
    return {"critere": r.code, "recommandation": r.reco_a_retenir or None, "gravite": r.gravite}.get(champ)


def est_refuse(memo, constat, champ, valeur, ref=None):
    d = (memo or {}).get(cle_constat(constat), {}).get(champ, {})
    return valeur is not None and any(meme_valeur(champ, valeur, x, ref) for x in d.get("refuses", []))


def noter(memo, constat, champ, action, proposee=None, finale=None, adoptees=None, ref=None):
    """Mémorise la décision du designer sur un champ d'un constat (voir plus haut)."""
    entree = memo.setdefault(cle_constat(constat), {})
    d = entree.setdefault(champ, {})
    refuses = d.setdefault("refuses", [])
    if action in ("valider", "modifier"):
        if "adopte" in d:  # avis adopté puis corrigé : la correction est adoptée à son tour
            d["adopte"][champ] = finale
        else:
            d["valeur"] = finale
    elif action == "refuser":
        d.pop("valeur", None)
        if proposee is not None and not any(meme_valeur(champ, proposee, x, ref) for x in refuses):
            refuses.append(str(proposee))
    elif action == "revenir":  # retour à la saisie du designer après avoir adopté l'avis de l'IA
        d.pop("adopte", None)
    elif action == "adopter":
        d["adopte"] = dict(adoptees or {})
    elif action == "ignorer":
        if proposee is not None and not any(meme_valeur(champ, proposee, x, ref) for x in refuses):
            refuses.append(str(proposee))
    elif action == "reconsiderer":
        d["refuses"] = [x for x in refuses if not meme_valeur(champ, proposee, x, ref)]
    for k in [k for k, v in entree.items() if not v.get("refuses") and "valeur" not in v and "adopte" not in v]:
        del entree[k]
    if not entree:
        del memo[cle_constat(constat)]


def refus_par_ligne(audit, memo, ref=None):
    """{ligne: {champ: [valeurs refusées]}} : ce que l'IA ne doit pas reproposer pour chaque constat."""
    resultat = {}
    for c in audit.constats:
        e = (memo or {}).get(cle_constat(c))
        refus = {champ: d["refuses"] for champ, d in (e or {}).items() if d.get("refuses")}
        if refus:
            resultat[c.ligne] = refus
    return resultat


def appliquer_decisions(audit, memo, ref=None, langue="fr"):
    """Après une nouvelle analyse : retire les propositions déjà refusées, remet les valeurs validées ou corrigées
    et adopte de nouveau les avis adoptés. Une cellule remplie par le designer dans le fichier n'est pas touchée."""
    if not memo:
        return
    for c in audit.constats:
        entree = memo.get(cle_constat(c))
        if not entree:
            continue
        for champ, d in entree.items():
            ajouts = audit.completions.get(c.ligne, {})
            comp = ajouts.get(champ)
            if comp and comp[1] != VALIDE and any(meme_valeur(champ, comp[0], x, ref) for x in d.get("refuses", [])):
                del ajouts[champ]
                c.valeurs[champ] = None
                if not ajouts:
                    audit.completions.pop(c.ligne, None)
                comp = None
            if "valeur" in d and not _vide(d["valeur"]) and (comp is not None or _vide(c[champ])):
                audit.completions.setdefault(c.ligne, {})[champ] = (d["valeur"], VALIDE, t("compl.reprise", langue))
                c.valeurs[champ] = d["valeur"]
                audit.colonnes.setdefault(champ, None)
            if d.get("adopte") and any(not meme_valeur(k, c[k], v, ref) for k, v in d["adopte"].items()):
                adopter(audit, c.ligne, d["adopte"], t("compl.reprise", langue))
