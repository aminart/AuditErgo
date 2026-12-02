import { useEffect, useRef, useState, type Dispatch, type SetStateAction } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { api, type ValeurRapport } from "../api";
import { demanderNotification, useSuiviTache } from "../suiviTache";
import { LangueContext, useLangue, useT } from "../i18n";
import type { Config, EtatAudit, Langue, Rapport } from "../types";
import ChoixModele from "../components/ChoixModele";
import { Alerte, Bouton, Icone, Lien, Progression, cx } from "../components/ui";
import RapportVue from "../components/RapportVue";

// Dans le fichier exporté : impression toujours en clair (comme l'application) et sommaire qui suit la lecture
const SCRIPT_EXPORT = `(function(){var h=document.documentElement,t=h.dataset.theme;
addEventListener("beforeprint",function(){h.dataset.theme="light"});addEventListener("afterprint",function(){h.dataset.theme=t});
var nav=document.querySelector("[data-sommaire]");if(!nav)return;var liens=[].slice.call(nav.querySelectorAll("a"));
var on=["bg-marque-doux","font-medium","text-marque"],off=["text-texte-2","hover:bg-surface-2","hover:text-texte"];
function maj(){var c=liens[0];liens.forEach(function(a){var s=document.getElementById(a.getAttribute("href").slice(1));if(s&&s.getBoundingClientRect().top<160)c=a});
liens.forEach(function(a){var x=a===c;a.classList.remove.apply(a.classList,x?off:on);a.classList.add.apply(a.classList,x?on:off);if(x)a.setAttribute("aria-current","location");else a.removeAttribute("aria-current")})}
addEventListener("scroll",maj,{passive:true});maj()})();`;

/** Page HTML autonome, identique au rapport affiché (mise en page, couleurs, thème, sommaire) : le rapport rendu
 * hors mode édition, les styles de l'application, et le contenu rédigé (JSON) pour pouvoir le mettre à jour plus
 * tard en le redéposant. */
export async function pageHtml(r: Rapport, titre: string, contenu: string, langue: Langue) {
  const corps = renderToStaticMarkup(<LangueContext.Provider value={langue}><RapportVue r={r} exporte /></LangueContext.Provider>);
  let css = "";
  for (const feuille of Array.from(document.styleSheets)) {
    try { css += Array.from(feuille.cssRules).map((x) => x.cssText).join("\n"); } catch { /* feuille inaccessible */ }
  }
  const theme = document.documentElement.dataset.theme === "dark" ? "dark" : "light";
  return `<!doctype html><html lang="${langue}" data-theme="${theme}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><meta name="generator" content="AuditErgo"><title>${titre.replace(/</g, "&lt;")}</title>
<style>${css}\n[data-sommaire]{top:1rem}</style></head><body>
<main class="print-plein mx-auto max-w-[1240px] px-4 py-6 sm:px-8 lg:py-10">${corps}</main>
${contenu ? `<script type="application/json" id="audit-ergo-rapport">${contenu.replace(/</g, "\\u003c")}</script>` : ""}
<script>${SCRIPT_EXPORT}</script></body></html>`;
}

function telecharger(contenu: string, nom: string) {
  const lien = document.createElement("a");
  lien.href = URL.createObjectURL(new Blob([contenu], { type: "text/html;charset=utf-8" }));
  lien.download = nom;
  lien.click();
  setTimeout(() => URL.revokeObjectURL(lien.href), 1000);
}

export default function PageRapport({ config, etat, rapport, setRapport, setEtat, allerRelecture }: {
  config: Config; etat: EtatAudit | null; rapport: Rapport | null; setRapport: (r: Rapport | null) => void;
  setEtat: Dispatch<SetStateAction<EtatAudit | null>>; allerRelecture: () => void;
}) {
  const t = useT();
  const lg = useLangue();
  const [erreur, setErreur] = useState("");
  // Rédaction du rapport : son suivi reprend au retour sur cet écran ou après un rechargement de la page
  const { progression, setProgression, suivre } = useSuiviTache<Rapport>("rapport", etat?.tache, (r) => {
    setRapport(r);
    setEtat((p) => p && { ...p, rapport: "a_jour", tache: null });
  }, (e) => {
    setErreur(e.message);
    setEtat((p) => p && { ...p, tache: null });
  }, t("r.termine"));
  const [edition, setEdition] = useState(false);
  const [enregistre, setEnregistre] = useState(false);
  const entree = useRef<HTMLInputElement>(null);

  // Rapport déjà généré (séance précédente, autre page) : rechargé depuis le serveur
  useEffect(() => {
    if (etat && etat.rapport !== "aucun" && !rapport) api.rapport(etat.id).then(setRapport).catch(() => undefined);
  }, [etat?.id, etat?.rapport]); // eslint-disable-line

  if (!etat) {
    return (
      <div className="space-y-6">
        <header>
          <h1 className="nn-page-title">{t("r.titre")}</h1>
          <p className="mt-1 max-w-3xl text-sm text-texte-2">{t("r.intro")}</p>
        </header>
        <div className="carte grid min-h-64 place-items-center border-dashed p-8 text-center">
          <div>
            <Icone nom="rapport" className="mx-auto mb-3 size-8 text-texte-3" />
            <p className="text-sm text-texte-2">{t("r.sans_audit")}</p>
            <Bouton variante="primaire" className="mt-4" onClick={allerRelecture}>{t("r.aller_relecture")}</Bouton>
          </div>
        </div>
      </div>
    );
  }

  const generer = async (avecIA: boolean, forcer = false) => {
    if (rapport?.modifie && !window.confirm(t("r.confirmer"))) return;
    setEdition(false);
    setErreur(""); setProgression({ fait: 0, total: avecIA ? 2 : 0, restant: null });
    if (avecIA) demanderNotification();
    try {
      const tache = await api.genererRapport(etat.id, avecIA, forcer, lg);
      setEtat((p) => p && { ...p, tache: { id: tache.id, nom: "rapport" } });
      await suivre(tache);
    } catch (e) { setErreur((e as Error).message); setProgression(null); }
  };

  /** Mise à jour d'une version précédente : `fichier` exporté (HTML ou Word), ou à défaut le rapport actuel */
  const mettreAJour = async (fichier: File | null) => {
    setEdition(false);
    setErreur(""); setProgression({ fait: 0, total: iaDispo ? 2 : 0, restant: null });
    if (iaDispo) demanderNotification();
    try {
      const tache = await api.mettreAJourRapport(etat.id, fichier, iaDispo, lg);
      setEtat((p) => p && { ...p, tache: { id: tache.id, nom: "rapport" } });
      await suivre(tache);
    } catch (e) { setErreur((e as Error).message); setProgression(null); }
  };

  const actuel = etat.rapport !== "aucun" ? rapport : null;
  const perime = etat.rapport === "perime";
  const modifier = async (chemin: string, valeur?: ValeurRapport, action = "modifier") => {
    try {
      setRapport(await api.modifierRapport(etat.id, chemin, valeur, action));
      setEnregistre(true);
      setTimeout(() => setEnregistre(false), 1800);
    } catch (e) { setErreur((e as Error).message); }
  };
  const stem = etat.nom.replace(/\.xlsx$/i, "");
  const iaDispo = config.ia.active;
  const nbPropositions = actuel ? Object.keys(actuel.propositions ?? {}).length + (actuel.nouveaux?.length ?? 0) : 0;
  const exporterHtml = async () => {
    if (!actuel) return;
    let contenu = "";
    try { contenu = await api.contenuRapport(etat.id); } catch { /* export sans contenu embarqué */ }
    telecharger(await pageHtml(actuel, `${actuel.libelles.titre} – ${stem}`, contenu, lg), `${stem}_rapport.html`);
  };
  const importer = (
    <>
      <input ref={entree} type="file" accept=".html,.htm,.docx,.json" className="hidden" aria-hidden="true" tabIndex={-1}
        onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) mettreAJour(f); }} />
      <Bouton variante="discret" icone="importer" disabled={!!etat.tache} title={t("r.importer_aide")} onClick={() => entree.current?.click()}>{t("r.importer")}</Bouton>
    </>
  );

  return (
    <div className="space-y-6">
      <div className="no-print space-y-4">
        <header className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h1 className="nn-page-title">{t("r.titre")}</h1>
            <p className="mt-1 max-w-3xl text-sm text-texte-2">{t("r.intro")}</p>
          </div>
          {actuel && (
            <div className="flex flex-wrap gap-2">
              <Bouton variante={edition ? "primaire" : "secondaire"} icone={edition ? "check" : "crayon"} disabled={!!etat.tache} onClick={() => setEdition(!edition)}>
                {edition ? t("r.terminer") : t("r.modifier")}
              </Bouton>
              <Bouton icone="imprimer" onClick={() => window.print()}>{t("r.imprimer")}</Bouton>
              <Bouton icone="html" onClick={exporterHtml}>{t("r.html")}</Bouton>
              <Lien variante="primaire" icone="word" href={api.rapportWordUrl(etat.id)} download={`${stem}_rapport.docx`}>{t("r.word")}</Lien>
            </div>
          )}
        </header>

        {erreur && <Alerte ton="danger">{erreur}</Alerte>}
        {etat.tache?.nom === "ia" && <Alerte ton="ia">{t("r.analyse_en_cours")}</Alerte>}
        {!etat.ia && !actuel && !etat.tache && <Alerte ton="info">{t("r.conseil")}</Alerte>}
        {etat.a_valider > 0 && <Alerte ton="ia">{t("r.a_valider", { n: etat.a_valider })}</Alerte>}
        {perime && actuel && <Alerte ton="alerte">{actuel.modifie ? t("r.perime_garde") : t("r.perime")}</Alerte>}

        {progression ? (
          <div className="carte p-5">
            <Progression fait={progression.fait} total={progression.total} libelle={t("r.progression", { f: progression.fait, n: progression.total || 2 })} />
          </div>
        ) : (
          <div className="flex flex-wrap items-center gap-3">
            <ChoixModele compact />
            {actuel && (
              <Bouton variante={perime ? "primaire" : "secondaire"} icone="rafraichir" disabled={!!etat.tache} title={t("r.maj_aide")} onClick={() => mettreAJour(null)}>
                {t("r.maj")}
              </Bouton>
            )}
            <Bouton variante={actuel ? "secondaire" : "primaire"} icone="ia" disabled={!iaDispo || !!etat.tache} onClick={() => generer(true, !!actuel && !perime)}>
              {actuel ? t("r.regenerer") : t("r.generer")}
            </Bouton>
            <Bouton variante="discret" disabled={!!etat.tache} onClick={() => generer(false)}>{t("r.generer_sans_ia")}</Bouton>
            {importer}
          </div>
        )}

        {nbPropositions > 0 && (
          <Alerte ton="ia" action={<Bouton variante="discret" className="text-xs" icone="check" onClick={() => modifier("", undefined, "tout_accepter")}>{t("r.tout_accepter")}</Bouton>}>
            {t("r.propositions", { n: nbPropositions })}
          </Alerte>
        )}
        {actuel?.mise_a_jour && !edition && <p className="text-xs text-texte-3">{t("r.maj_de", { d: new Date(actuel.mise_a_jour).toLocaleDateString(lg) })}</p>}
        {edition && <Alerte ton="info" titre={t("r.modifier")}>{t("r.edition_aide")}</Alerte>}
        {actuel && !edition && actuel.modifie && <Alerte ton="ia">{t("r.modifie")}</Alerte>}
        {actuel && !edition && (
          actuel.erreur ? <Alerte ton="alerte">{t("r.erreur", { e: actuel.erreur })}</Alerte>
            : actuel.ia ? <Alerte ton="ok">{t("r.ok")}</Alerte> : <Alerte ton="info">{t("r.sans_ia")}</Alerte>
        )}
      </div>

      {actuel && <RapportVue r={actuel} edition={edition} modifier={modifier} />}
      <div aria-live="polite" className={cx("no-print fixed right-6 bottom-6 flex items-center gap-2 rounded-md bg-ok px-3.5 py-2 text-sm font-medium text-white shadow-lg transition-all dark:text-[#0f1a12]",
        enregistre ? "translate-y-0 opacity-100" : "pointer-events-none translate-y-2 opacity-0")}>
        <Icone nom="check" className="size-4" />{t("r.enregistre")}
      </div>
    </div>
  );
}
