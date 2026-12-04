import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { formater, useT } from "../i18n";
import type { ValeurRapport } from "../api";
import type { Probleme, Rapport } from "../types";
import { BarreRepartition, BarresHorizontales, EchelleMaturite, PastilleGravite, couleurGravite } from "./graphiques";
import { Icone, cx } from "./ui";

/** Modification du rapport : `action` vaut « modifier » par défaut (voir api.modifierRapport). */
export type Modifier = (chemin: string, valeur?: ValeurRapport, action?: string) => void;

/* --- Passages modifiables : texte lu à l'écran, zone de saisie en mode édition ------------------------ */

type Contexte = {
  actif: boolean; modifier: Modifier; aRediger: string; exporte: boolean;
  propositions: Record<string, ValeurRapport>; nouveaux: string[]; L: (cle: string) => string;
};
const Edition = createContext<Contexte>({ actif: false, modifier: () => undefined, aRediger: "", exporte: false, propositions: {}, nouveaux: [], L: (c) => c });
const CHAMP_BASE = "resize-none rounded-md border border-dashed border-accent bg-info-doux/40 px-3 py-2 text-[15px] leading-relaxed text-texte focus:border-solid focus:outline-none focus:ring-2 focus:ring-accent/25";
const CHAMP_EDITION = `w-full ${CHAMP_BASE}`;
// Titre ou intertitre en édition : il garde son apparence, souligné en pointillé
const CHAMP_TITRE = "inline-block max-w-full rounded-sm border-0 border-b border-dashed border-accent bg-info-doux/40 px-1 font-[inherit] text-[inherit] tracking-[inherit] text-inherit focus:outline-none focus:ring-2 focus:ring-accent/25";
const OUTIL = "no-print grid size-7 place-items-center rounded-md text-texte-2 hover:bg-surface-2 hover:text-texte disabled:opacity-30";

/** Section du rapport en cours de lecture (la dernière dont le titre est passé sous le sommaire). */
function useSectionVisible(ids: string[]) {
  const [actif, setActif] = useState(ids[0]);
  useEffect(() => {
    const surveiller = () => {
      let courant = ids[0];
      for (const id of ids) {
        const el = document.getElementById(id);
        if (el && el.getBoundingClientRect().top < 160) courant = id;
      }
      setActif(courant);
    };
    surveiller();
    window.addEventListener("scroll", surveiller, { passive: true });
    return () => window.removeEventListener("scroll", surveiller);
  }, [ids.join()]); // eslint-disable-line
  return actif;
}

function ajuster(el: HTMLTextAreaElement | null) {
  if (el) { el.style.height = "auto"; el.style.height = `${el.scrollHeight + 2}px`; }
}

/** Zone de saisie qui grandit avec son contenu ; enregistre en quittant le champ si le texte a changé. */
function Saisie({ valeur, enregistrer, lignes = false, libelle, className }: { valeur: string; enregistrer: (v: string) => void; lignes?: boolean; libelle?: string; className?: string }) {
  return (
    <textarea ref={ajuster} key={valeur} defaultValue={valeur} aria-label={libelle}
      rows={lignes ? 3 : 1} className={cx(CHAMP_EDITION, className)} onInput={(e) => ajuster(e.currentTarget)}
      onBlur={(e) => { if (e.currentTarget.value.trim() !== valeur.trim()) enregistrer(e.currentTarget.value); }} />
  );
}

function ARediger() {
  const { aRediger } = useContext(Edition);
  return <span className="a-rediger">{aRediger}</span>;
}

function texteDe(v: ValeurRapport) {
  return Array.isArray(v) ? v.map((x) => `• ${x}`).join("\n") : String(v);
}

/** Passage réécrit par l'IA lors d'une mise à jour : le designer accepte la nouvelle version ou garde l'ancienne
 * (qui ne sera plus modifiée par les mises à jour suivantes). Rien n'en paraît à l'impression ni à l'export. */
function Proposee({ chemin, children, ancien }: { chemin: string; children: ReactNode; ancien?: (v: ValeurRapport) => ReactNode }) {
  const { propositions, modifier, exporte, L } = useContext(Edition);
  const [voir, setVoir] = useState(false);
  if (exporte || !(chemin in propositions)) return <>{children}</>;
  const avant = propositions[chemin];
  return (
    <div className="proposition rounded-md border border-ia/40 bg-ia-doux/40 px-3 py-2">
      <div className="no-print mb-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs">
        <span className="inline-flex items-center gap-1 font-semibold text-ia"><Icone nom="ia" className="size-3.5" />{L("maj.propose")}</span>
        <button type="button" className="font-medium text-ok hover:underline" onClick={() => modifier(chemin, undefined, "accepter")}>{L("maj.accepter")}</button>
        <button type="button" className="font-medium text-danger hover:underline" onClick={() => modifier(chemin, undefined, "refuser")}>{L("maj.refuser")}</button>
        <button type="button" className="text-texte-2 hover:underline" aria-expanded={voir} onClick={() => setVoir(!voir)}>{L("maj.voir_ancien")}</button>
      </div>
      {children}
      {voir && <div className="no-print mt-2 rounded border border-bord bg-surface px-3 py-2 text-sm whitespace-pre-line text-texte-2">{ancien ? ancien(avant) : texteDe(avant) || "—"}</div>}
    </div>
  );
}

/** Partie (chantier, quick win, suite) ajoutée par l'IA lors d'une mise à jour. */
function Nouveau({ chemin }: { chemin: string }) {
  const { nouveaux, modifier, exporte, L } = useContext(Edition);
  if (exporte || !nouveaux.includes(chemin)) return null;
  return (
    <div className="no-print flex flex-wrap items-center gap-x-3 gap-y-1 rounded-md border border-ia/40 bg-ia-doux/40 px-3 py-1.5 text-xs">
      <span className="inline-flex items-center gap-1 font-semibold text-ia"><Icone nom="ia" className="size-3.5" />{L("maj.nouveau")}</span>
      <button type="button" className="font-medium text-ok hover:underline" onClick={() => modifier(chemin, undefined, "accepter")}>{L("maj.garder")}</button>
      <button type="button" className="font-medium text-danger hover:underline" onClick={() => modifier(chemin, undefined, "refuser")}>{L("maj.retirer")}</button>
    </div>
  );
}

/** Paragraphe du rapport ; vide, il est signalé « à rédiger ». */
function Texte({ chemin, texte, titre }: { chemin?: string; texte: string; titre?: ReactNode }) {
  const { actif, modifier } = useContext(Edition);
  const corps = actif && chemin ? <Saisie valeur={texte} libelle={typeof titre === "string" ? titre : undefined} lignes enregistrer={(v) => modifier(chemin, v)} />
    : texte ? <p className="leading-relaxed whitespace-pre-line">{texte}</p> : <p><ARediger /></p>;
  return (
    <div className="bloc">
      {titre && <h4 className="mb-1 text-sm font-semibold text-texte">{titre}</h4>}
      {chemin ? <Proposee chemin={chemin}>{corps}</Proposee> : corps}
    </div>
  );
}

/** Liste à puces ; en mode édition, un élément par ligne. */
function Liste({ chemin, elements }: { chemin?: string; elements: string[] }) {
  const { actif, modifier } = useContext(Edition);
  const corps = actif && chemin ? <Saisie valeur={elements.join("\n")} lignes enregistrer={(v) => modifier(chemin, v.split("\n"))} />
    : elements.length ? <ul className="list-disc space-y-1 pl-5">{elements.map((e, i) => <li key={i}>{e}</li>)}</ul> : <p><ARediger /></p>;
  return chemin ? <Proposee chemin={chemin}>{corps}</Proposee> : corps;
}

/** Texte court (titre, cellule de tableau). */
function Court({ chemin, texte, vide, className }: { chemin: string; texte: string; vide?: boolean; className?: string }) {
  const { actif, modifier } = useContext(Edition);
  const corps = actif ? <Saisie valeur={texte} className={className} enregistrer={(v) => modifier(chemin, v)} /> : <>{texte || (vide ? <ARediger /> : null)}</>;
  return <Proposee chemin={chemin}>{corps}</Proposee>;
}

/** Liste de choix (impact, effort, horizon) ; hors édition, `affichage`. */
function Choix({ chemin, valeur, options, affichage }: { chemin: string; valeur: string; options: [string, string][]; affichage: ReactNode }) {
  const { actif, modifier, L } = useContext(Edition);
  const corps = actif ? (
    <select className={cx(CHAMP_BASE, "w-auto py-1 text-sm")} value={valeur} onChange={(e) => modifier(chemin, e.target.value)} aria-label={L(chemin.split(".").pop() === "impact" ? "impact_court" : chemin.split(".").pop() ?? "")}>
      {options.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
    </select>
  ) : affichage;
  return <Proposee chemin={chemin} ancien={(v) => options.find(([k]) => k === v)?.[1] ?? String(v)}>{corps}</Proposee>;
}

/** Monter, descendre ou supprimer une partie (mode édition). */
function Outils({ liste, i, n, libelle }: { liste: string; i: number; n: number; libelle: string }) {
  const { actif, modifier, L } = useContext(Edition);
  if (!actif) return null;
  return (
    <span className="no-print ml-auto flex shrink-0 items-center">
      <button type="button" className={OUTIL} disabled={i === 0} title={L("ed.monter")} aria-label={`${L("ed.monter")} : ${libelle}`} onClick={() => modifier(`${liste}.${i}`, undefined, "monter")}><Icone nom="fleche" className="size-4 -rotate-90" /></button>
      <button type="button" className={OUTIL} disabled={i === n - 1} title={L("ed.descendre")} aria-label={`${L("ed.descendre")} : ${libelle}`} onClick={() => modifier(`${liste}.${i}`, undefined, "descendre")}><Icone nom="fleche" className="size-4 rotate-90" /></button>
      <button type="button" className={cx(OUTIL, "hover:text-danger")} title={L("ed.supprimer")} aria-label={`${L("ed.supprimer")} : ${libelle}`} onClick={() => modifier(`${liste}.${i}`, undefined, "supprimer")}><Icone nom="croix" className="size-4" /></button>
    </span>
  );
}

function Ajouter({ liste, libelle }: { liste: string; libelle: string }) {
  const { actif, modifier } = useContext(Edition);
  if (!actif) return null;
  return (
    <button type="button" className="no-print btn-discret border border-dashed border-bord text-sm" onClick={() => modifier(liste, "", "ajouter")}>
      <Icone nom="plus" className="size-4" />{libelle}
    </button>
  );
}

/** Titre ou intertitre du rapport, réécrit en mode édition (vide : libellé d'origine) ; `long` : paragraphe. */
function Lib({ k, long = false }: { k: string; long?: boolean }) {
  const { actif, modifier, L } = useContext(Edition);
  if (!actif) return <>{L(k)}</>;
  const valeur = L(k);
  if (long) return <Saisie valeur={valeur} libelle={valeur} enregistrer={(v) => modifier(`libelles.${k}`, v)} />;
  return (
    <input key={valeur} type="text" defaultValue={valeur} aria-label={valeur} size={Math.max(8, valeur.length + 1)} className={CHAMP_TITRE}
      onBlur={(e) => { if (e.currentTarget.value.trim() !== valeur.trim()) modifier(`libelles.${k}`, e.currentTarget.value); }}
      onKeyDown={(e) => { if (e.key === "Enter") e.currentTarget.blur(); }} />
  );
}

function Tableau({ entetes, lignes, classes }: { entetes: ReactNode[]; lignes: ReactNode[][]; classes?: string[] }) {
  return (
    <div className="overflow-x-auto rounded-md border border-bord">
      <table className="w-full text-sm">
        <thead className="bg-primary text-left text-xs text-on-primary">
          <tr>{entetes.map((h, i) => <th key={i} className={cx("px-3 py-2 font-semibold", classes?.[i]?.split(" ").filter((c) => c === "text-right" || c === "text-center").join(" "))}>{h}</th>)}</tr>
        </thead>
        <tbody className="divide-y divide-bord">
          {lignes.map((l, i) => <tr key={i} className="align-top even:bg-surface-2/50">{l.map((c, j) => <td key={j} className={cx("px-3 py-2", classes?.[j])}>{c}</td>)}</tr>)}
        </tbody>
      </table>
    </div>
  );
}

// Textes de l'interface d'édition (hors rapport) : ajoutés aux libellés du rapport, dans sa langue
const OUTILS_EDITION: Record<string, [string, string]> = {
  "maj.propose": ["Mis à jour par l'IA", "Updated by the AI"],
  "maj.accepter": ["Accepter", "Accept"],
  "maj.refuser": ["Garder l'ancienne version", "Keep the previous version"],
  "maj.voir_ancien": ["Voir l'ancienne version", "See the previous version"],
  "maj.nouveau": ["Ajouté par l'IA lors de la mise à jour", "Added by the AI during the update"],
  "maj.garder": ["Garder", "Keep"],
  "maj.retirer": ["Retirer", "Remove"],
  "ed.monter": ["Monter", "Move up"],
  "ed.descendre": ["Descendre", "Move down"],
  "ed.supprimer": ["Supprimer", "Delete"],
  "ed.ajouter_chantier": ["Ajouter un chantier", "Add an initiative"],
  "ed.ajouter_qw": ["Ajouter un quick win", "Add a quick win"],
  "ed.ajouter_suite": ["Ajouter une suite", "Add a next step"],
  "ed.titre": ["Titre", "Title"],
  "ed.description": ["Description", "Description"],
  "ed.aucun_theme": ["Aucune thématique", "No theme"],
};

const CONTEXTE: [string, string][] = [["produit", "produit"], ["version_produit", "version"], ["client", "client"], ["cible", "cible"],
  ["plateforme", "plateforme"], ["parcours", "parcours"], ["designer", "designer"], ["date", "date"]];

/** Rapport de synthèse en HTML : même contenu que le rapport Word, lisible à l'écran et imprimable. En mode
 * édition, tout ce qui est rédigé se corrige sur place (textes, titres, informations, impact, effort…) et les
 * chantiers, quick wins et suites s'ajoutent, se suppriment et se réordonnent ; les exports reprennent tout.
 * `exporte` : rendu du fichier HTML exporté (sans les propositions de l'IA en attente). */
export default function RapportVue({ r, edition = false, modifier = () => undefined, exporte = false }: { r: Rapport; edition?: boolean; modifier?: Modifier; exporte?: boolean }) {
  const lg = r.langue === "en" ? 1 : 0;
  const L = (cle: string, v?: Record<string, string | number>) => {
    const texte = r.libelles[cle] ?? OUTILS_EDITION[cle]?.[lg] ?? cle;
    return v ? formater(texte, v) : texte;
  };
  const f = r.faits;
  const ctx = f.contexte;
  const parCle = Object.fromEntries(f.problemes.map((p) => [p.cle, p])) as Record<string, Probleme>;
  const gLib = (g: number | null) => (g ? r.gravites.find((x) => x.niveau === g)?.libelle ?? "" : L("non_renseignee"));
  const impact = (k: string) => (k ? L(`impact.${k}`) : "—");
  const effort = (k: string) => (k ? L(`effort.${k}`) : "—");
  const nbConstats = f.problemes.length + f.points_forts.length;
  const actifEdition = edition && !exporte;

  const Gravite = ({ g }: { g: number | null }) => <PastilleGravite niveau={g} libelle={gLib(g)} />;

  const infos: [string, string | number | undefined][] = [
    ...CONTEXTE.map(([cle, lib]) => [L(lib), ctx[cle]] as [string, string | number | undefined]),
    [L("referentiel"), `v${f.version_referentiel}`],
  ];
  const niveauxGravite = ["1", "2", "3", "4", ...(f.gravites.aucune ? ["aucune"] : [])];
  const sommaire = [["s1", "1"], ["s2", "2"], ["s3", "3"], ["s4", "4"], ["annexes", ""]] as const;
  const t = useT();
  const actif = useSectionVisible(sommaire.map(([cle]) => `r-${cle}`));
  // Dans l'application, l'adresse (#relecture, #rapport…) désigne l'écran : on défile sans la changer.
  // Dans le rapport HTML exporté, le lien ordinaire (#r-s1…) fonctionne.
  const aller = (e: React.MouseEvent, cle: string) => {
    e.preventDefault();
    document.getElementById(`r-${cle}`)?.scrollIntoView({ behavior: "smooth", block: "start" });
  };
  const recurrents = r.themes.filter((th) => th.recurrent);
  const detailles = f.problemes.some((p) => p.justification || p.recommandation);
  const tries = [...f.problemes].sort((a, b) => (b.gravite ?? 0) - (a.gravite ?? 0) || a.ecran.localeCompare(b.ecran));
  const impacts: [string, string][] = ["fort", "moyen", "modere"].map((k) => [k, impact(k)]);
  const efforts: [string, string][] = [["", "—"], ...["faible", "moyen", "eleve"].map((k) => [k, effort(k)] as [string, string])];
  const horizons: [string, string][] = ["moyen", "long"].map((k) => [k, L(`horizon.${k}`)]);

  return (
    <Edition.Provider value={{ actif: actifEdition, modifier, aRediger: L("a_rediger"), exporte, propositions: r.propositions ?? {}, nouveaux: r.nouveaux ?? [], L }}>
    {/* Sommaire qui reste visible pendant la lecture (à l'écran et dans le HTML exporté, pas à l'impression) */}
    <nav aria-label={t("r.sommaire")} data-sommaire className="no-print sticky top-16 z-20 mx-auto mb-4 flex max-w-4xl gap-1 overflow-x-auto rounded-full border border-bord bg-surface/95 p-1 text-sm shadow-sm backdrop-blur">
      {sommaire.map(([cle, n]) => (
        <a key={cle} href={`#r-${cle}`} onClick={(e) => aller(e, cle)} aria-current={actif === `r-${cle}` ? "location" : undefined}
          className={cx("shrink-0 rounded-full px-3 py-1 whitespace-nowrap", actif === `r-${cle}` ? "bg-marque-doux font-medium text-marque" : "text-texte-2 hover:bg-surface-2 hover:text-texte")}>
          {n && `${n}. `}{L(cle)}
        </a>
      ))}
    </nav>
    <article id="rapport" className="rapport carte mx-auto max-w-4xl space-y-12 px-6 py-10 text-[15px] text-texte sm:px-12 sm:py-14">
      {/* Page de titre */}
      <header className="border-b border-bord pb-10">
        <p className="text-sm font-semibold tracking-widest text-texte-3 uppercase"><Lib k="sous_titre" /></p>
        <h1 className="mt-2 text-4xl font-bold tracking-tight text-marque"><Lib k="titre" /></h1>
        {ctx.produit && !actifEdition && <p className="mt-2 text-xl text-texte-2">{ctx.produit}</p>}
        {actifEdition ? (
          <dl className="mt-8 grid gap-x-8 gap-y-2 text-sm sm:grid-cols-2">
            {CONTEXTE.map(([cle, lib]) => (
              <div key={cle} className="flex items-center gap-2"><dt className="w-36 shrink-0 font-semibold">{L(lib)} :</dt>
                <dd className="min-w-0 flex-1"><Saisie valeur={String(ctx[cle] ?? "")} libelle={L(lib)} className="py-1 text-sm" enregistrer={(v) => modifier(`contexte.${cle}`, v)} /></dd></div>
            ))}
          </dl>
        ) : (
          <dl className="mt-8 grid gap-x-8 gap-y-2 text-sm sm:grid-cols-2">
            {infos.filter(([, v]) => v !== undefined && v !== "").map(([k, v]) => (
              <div key={k} className="flex gap-2"><dt className="font-semibold">{k} :</dt><dd className="text-texte-2">{v}</dd></div>
            ))}
          </dl>
        )}
        <p className="mt-6 text-xs text-texte-3 italic">{r.ia ? L("redaction_ia", { m: r.modele }) : L("redaction_sans_ia")}</p>
        {r.erreur && <p className="mt-1 text-xs text-danger italic">{L("erreur_ia", { e: r.erreur })}</p>}
        <nav className="no-print mt-8 flex flex-wrap gap-2 text-sm">
          {sommaire.map(([cle, n]) => <a key={cle} href={`#r-${cle}`} onClick={(e) => aller(e, cle)} className="rounded-full border border-bord px-3 py-1 text-texte-2 hover:bg-surface-2 hover:text-texte">{n && `${n}. `}{L(cle)}</a>)}
        </nav>
      </header>

      {/* 1. Synthèse générale */}
      <section id="r-s1" className="scroll-mt-32 space-y-8">
        <h2>1. <Lib k="s1" /></h2>
        <div className="bloc rounded-lg border-l-4 border-marque bg-marque-doux px-5 py-4">
          <h3 className="mb-1"><Lib k="en_bref" /></h3>
          <Texte chemin="resume" texte={r.resume} />
        </div>

        <div className="bloc space-y-3">
          <h3><Lib k="maturite" /></h3>
          <EchelleMaturite niveaux={r.maturites} actuel={r.maturite} indicatif={f.maturite_indicative} libelleIndicatif={r.langue === "en" ? "indicative" : "indicatif"} />
          <Proposee chemin="maturite" ancien={(v) => L("maturite_niveau", { n: Number(v), l: r.maturites[Number(v) - 1]?.libelle ?? "" })}>
            {actifEdition ? (
              <select className={cx(CHAMP_BASE, "w-auto font-semibold")} value={r.maturite} aria-label={L("maturite")}
                onChange={(e) => modifier("maturite", Number(e.target.value))}>
                {r.maturites.map((m) => <option key={m.niveau} value={m.niveau}>{L("maturite_niveau", { n: m.niveau, l: m.libelle })}</option>)}
              </select>
            ) : <p className="font-semibold">{L("maturite_niveau", { n: r.maturite, l: r.maturites[r.maturite - 1]?.libelle ?? "" })}</p>}
          </Proposee>
          <Texte chemin="maturite_justification" texte={r.maturite_justification} />
        </div>

        <div className="bloc space-y-4">
          <h3><Lib k="chiffres" /></h3>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            {[[L("nb_constats"), nbConstats], [L("nb_problemes"), f.problemes.length], [L("nb_points_forts"), f.points_forts.length], [L("nb_ecrans"), f.ecrans.length]].map(([k, v]) => (
              <div key={k} className="rounded-lg border border-bord px-4 py-3">
                <div className="text-3xl font-semibold tabular-nums">{v}</div>
                <div className="text-xs text-texte-2">{k}</div>
              </div>
            ))}
          </div>
          <div>
            <h4 className="mb-6 text-sm font-semibold"><Lib k="par_gravite" /></h4>
            <BarreRepartition unite={L("nb_problemes").toLowerCase()} segments={niveauxGravite.map((g) => ({
              cle: g, libelle: g === "aucune" ? L("non_renseignee") : `${g} · ${gLib(Number(g))}`, valeur: f.gravites[g] ?? 0, couleur: couleurGravite(g === "aucune" ? null : Number(g)),
            }))} />
          </div>
        </div>

        <div className="grid gap-8 sm:grid-cols-2">
          <div className="bloc"><h3 className="mb-2"><Lib k="forts" /></h3><Liste chemin="points_forts" elements={r.points_forts} /></div>
          <div className="bloc"><h3 className="mb-2"><Lib k="faiblesses" /></h3><Liste chemin="faiblesses" elements={r.faiblesses} /></div>
        </div>
        <div className="bloc"><h3 className="mb-2"><Lib k="recurrents" /></h3><Liste chemin="recurrents" elements={r.recurrents} /></div>
        <div className="bloc"><h3 className="mb-2"><Lib k="impact" /></h3><Texte chemin="impact" texte={r.impact} /></div>
      </section>

      {/* 2. Problèmes UX principaux */}
      <section id="r-s2" className="scroll-mt-32 saut-page space-y-8">
        <h2>2. <Lib k="s2" /></h2>
        <p className="text-texte-2">{L("s2_intro", { n: f.problemes.length, t: r.themes.length })}</p>
        {r.themes.length > 0 && (
          <div className="bloc carte p-4">
            <BarresHorizontales largeurLibelle="16rem" barres={r.themes.map((th, i) => ({
              cle: String(i), libelle: th.titre, valeur: th.problemes.length, couleur: couleurGravite(th.gravite_max),
              detail: L("meta_theme", { n: th.problemes.length, e: th.ecrans.length, g: gLib(th.gravite_max), t: th.recurrent ? L("recurrent") : L("isole") }),
            }))} />
            <p className="mt-3 text-xs text-texte-3">{L("nb_problemes")} · {L("gravite_max")}</p>
          </div>
        )}
        {r.themes.length > 0 && (
          <Tableau entetes={[L("theme"), L("nb_problemes"), L("nb_ecrans"), L("gravite_max"), L("tendance")]}
            classes={["", "text-right tabular-nums", "text-right tabular-nums", "", ""]}
            lignes={r.themes.map((th) => [th.titre, th.problemes.length, th.ecrans.length, <Gravite g={th.gravite_max} />, th.recurrent ? L("recurrent") : L("isole")])} />
        )}

        {r.themes.map((th, i) => {
          const exemples = th.problemes.map((k) => parCle[k]).filter(Boolean).sort((a, b) => (b.gravite ?? 0) - (a.gravite ?? 0)).slice(0, 4);
          return (
            <div key={i} className="space-y-4 border-t border-bord pt-6">
              <div>
                {actifEdition || `themes.${i}.titre` in (r.propositions ?? {}) && !exporte
                  ? <div className="flex items-center gap-2"><h3 className="shrink-0">2.{i + 1}</h3><div className="min-w-0 flex-1"><Court chemin={`themes.${i}.titre`} texte={th.titre} className="text-lg font-semibold" /></div></div>
                  : <h3>2.{i + 1} {th.titre}</h3>}
                <p className="mt-1 text-sm text-texte-2 italic">{L("meta_theme", { n: th.problemes.length, e: th.ecrans.length, g: gLib(th.gravite_max), t: th.recurrent ? L("recurrent") : L("isole") })}</p>
                {th.criteres.length > 0 && <p className="mt-1 text-sm"><span className="font-semibold">{L("criteres")} : </span>{th.criteres.slice(0, 5).map((c) => c.libelle).join(", ")}</p>}
              </div>
              <Texte chemin={`themes.${i}.description`} titre={<Lib k="observes" />} texte={th.description} />
              <Texte chemin={`themes.${i}.pourquoi`} titre={<Lib k="pourquoi" />} texte={th.pourquoi} />
              <Texte chemin={`themes.${i}.consequences`} titre={<Lib k="consequences" />} texte={th.consequences} />
              <div className="bloc">
                <h4 className="mb-2 text-sm font-semibold"><Lib k="representatifs" /></h4>
                <Tableau entetes={[L("ref"), L("ecran"), L("constat"), L("gravite")]} classes={["font-mono text-xs whitespace-nowrap", "", "", "whitespace-nowrap"]}
                  lignes={exemples.map((p) => [p.ref, p.ecran, p.constat, <Gravite g={p.gravite} />])} />
              </div>
            </div>
          );
        })}

        <div className="space-y-4 border-t border-bord pt-6">
          <h3>2.{r.themes.length + 1} <Lib k="tendances" /></h3>
          <p className="text-sm text-texte-2 italic"><Lib k="tendances_rec" long /></p>
          <Liste elements={recurrents.length ? recurrents.map((th) => `${th.titre} — ${L("n_problemes", { n: th.problemes.length })}, ${L("n_ecrans", { n: th.ecrans.length })} (${th.ecrans.slice(0, 6).join(", ")}${th.ecrans.length > 6 ? "…" : ""})`) : [L("aucun_rec")]} />
          <p className="text-sm text-texte-2 italic"><Lib k="tendances_iso" long /></p>
          <Liste elements={r.cas_isoles.length ? r.cas_isoles.map((i) => {
            const th = r.themes[i];
            return `${th.titre} — ` + th.problemes.slice(0, 3).map((k) => parCle[k]).filter(Boolean).map((p) => `${p.ref} (${p.ecran || "—"}, ${gLib(p.gravite)}) : ${p.constat}`).join(" ; ");
          }) : [L("aucun_iso")]} />
        </div>
      </section>

      {/* 3. Recommandations */}
      <section id="r-s3" className="scroll-mt-32 saut-page space-y-8">
        <h2>3. <Lib k="s3" /></h2>
        <p className="text-texte-2"><Lib k="s3_intro" long /></p>
        {r.recommandations.length > 0 && (
          <Tableau entetes={[L("rang"), L("chantier"), L("impact_court"), L("effort"), L("themes_traites")]} classes={["text-center tabular-nums", "font-medium", "", "", "text-texte-2"]}
            lignes={r.recommandations.map((c, i) => [i + 1, c.titre, impact(c.impact), effort(c.effort), c.themes.map((k) => r.themes[k]?.titre).join(", ")])} />
        )}
        {r.recommandations.map((c, i) => (
          <div key={i} className="space-y-3 border-t border-bord pt-6">
            <Nouveau chemin={`recommandations.${i}`} />
            {actifEdition || `recommandations.${i}.titre` in (r.propositions ?? {}) && !exporte
              ? <div className="flex items-center gap-2"><h3 className="shrink-0">3.{i + 1}</h3><div className="min-w-0 flex-1"><Court chemin={`recommandations.${i}.titre`} texte={c.titre} className="text-lg font-semibold" vide /></div><Outils liste="recommandations" i={i} n={r.recommandations.length} libelle={c.titre} /></div>
              : <h3>3.{i + 1} {c.titre || <ARedigerL texte={L("a_rediger")} />}</h3>}
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <Choix chemin={`recommandations.${i}.impact`} valeur={c.impact} options={impacts} affichage={
                <span className={cx("rounded-full px-2.5 py-1 font-medium", c.impact === "fort" ? "bg-danger-doux text-danger" : c.impact === "moyen" ? "bg-alerte-doux text-alerte" : "bg-ok-doux text-ok")}>{L("impact_court")} : {impact(c.impact)}</span>} />
              <Choix chemin={`recommandations.${i}.effort`} valeur={c.effort} options={efforts} affichage={
                <span className="rounded-full bg-surface-2 px-2.5 py-1 font-medium text-texte-2">{L("effort")} : {effort(c.effort)}</span>} />
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <Texte chemin={`recommandations.${i}.objectif`} titre={<Lib k="objectif" />} texte={c.objectif} />
              <Texte chemin={`recommandations.${i}.importance`} titre={<Lib k="importance" />} texte={c.importance} />
              <Texte chemin={`recommandations.${i}.benefices`} titre={<Lib k="benefices" />} texte={c.benefices} />
              <Texte chemin={`recommandations.${i}.problemes_resolus`} titre={<Lib k="resout" />} texte={c.problemes_resolus} />
            </div>
            {actifEdition ? (
              <fieldset className="no-print text-sm">
                <legend className="mb-1 font-semibold">{L("themes_traites")}</legend>
                <div className="flex flex-wrap gap-x-4 gap-y-1">
                  {r.themes.map((th, k) => (
                    <label key={k} className="inline-flex items-center gap-1.5">
                      <input type="checkbox" checked={c.themes.includes(k)} onChange={(e) => modifier(`recommandations.${i}.themes`, e.target.checked ? [...c.themes, k] : c.themes.filter((x) => x !== k))} />
                      {th.titre}
                    </label>
                  ))}
                </div>
              </fieldset>
            ) : c.themes.length > 0 && <p className="text-sm"><span className="font-semibold">{L("themes_traites")} : </span>{c.themes.map((k) => r.themes[k]?.titre).join(", ")} ({L("n_problemes", { n: c.nb_problemes })})</p>}
            {(c.pistes.length > 0 || actifEdition || `recommandations.${i}.pistes` in (r.propositions ?? {})) && <div className="bloc"><h4 className="mb-1 text-sm font-semibold"><Lib k="pistes" /></h4><Liste chemin={`recommandations.${i}.pistes`} elements={c.pistes} /></div>}
          </div>
        ))}
        <Ajouter liste="recommandations" libelle={L("ed.ajouter_chantier")} />
      </section>

      {/* 4. Prochaines étapes */}
      <section id="r-s4" className="scroll-mt-32 saut-page space-y-8">
        <h2>4. <Lib k="s4" /></h2>
        <div className="space-y-3">
          <h3>4.1 <Lib k="qw" /></h3>
          <p className="text-texte-2"><Lib k="qw_intro" long /></p>
          {r.quick_wins_candidats && <p className="text-sm text-texte-3 italic">{L("qw_candidats")}</p>}
          {r.quick_wins.length ? (
            <Tableau entetes={[L("action"), L("valeur"), L("constats_lies")]} classes={["", "", "font-mono text-xs"]}
              lignes={r.quick_wins.map((q, i) => [
                <div className="space-y-1.5">
                  <Nouveau chemin={`quick_wins.${i}`} />
                  {actifEdition ? <div className="flex items-start gap-1"><div className="min-w-0 flex-1 space-y-1.5"><Court chemin={`quick_wins.${i}.titre`} texte={q.titre} /><Court chemin={`quick_wins.${i}.description`} texte={q.description} /></div><Outils liste="quick_wins" i={i} n={r.quick_wins.length} libelle={q.titre} /></div>
                    : <><div className="font-medium"><Court chemin={`quick_wins.${i}.titre`} texte={q.titre} vide /></div>{(q.description || `quick_wins.${i}.description` in (r.propositions ?? {})) && <div className="mt-0.5 text-texte-2"><Court chemin={`quick_wins.${i}.description`} texte={q.description} /></div>}</>}
                </div>,
                <Court chemin={`quick_wins.${i}.valeur`} texte={q.valeur} vide />,
                q.problemes.map((k) => parCle[k]).filter(Boolean).map((p) => p.ecran ? `${p.ref} (${p.ecran})` : p.ref).join(", "),
              ])} />
          ) : <Texte texte="" />}
          <Ajouter liste="quick_wins" libelle={L("ed.ajouter_qw")} />
        </div>
        <div className="space-y-3">
          <h3>4.2 <Lib k="mlt" /></h3>
          {r.suites.length ? (
            <Tableau entetes={[L("horizon"), L("chantier"), L("objectif")]} classes={["whitespace-nowrap", "font-medium", ""]}
              lignes={r.suites.map((s, i) => [
                <div className="space-y-1.5"><Nouveau chemin={`suites.${i}`} /><Choix chemin={`suites.${i}.horizon`} valeur={s.horizon} options={horizons} affichage={L(`horizon.${s.horizon}`)} /></div>,
                <Court chemin={`suites.${i}.titre`} texte={s.titre} vide />,
                <div className="flex items-start gap-1"><div className="min-w-0 flex-1"><Court chemin={`suites.${i}.description`} texte={s.description} /></div><Outils liste="suites" i={i} n={r.suites.length} libelle={s.titre} /></div>,
              ])} />
          ) : <Texte texte="" />}
          <Ajouter liste="suites" libelle={L("ed.ajouter_suite")} />
        </div>
        <div className="space-y-3">
          <h3>4.3 <Lib k="demarche" /></h3>
          {actifEdition ? <Liste chemin="demarche" elements={r.demarche} /> : <Proposee chemin="demarche"><ol className="space-y-2">
            {r.demarche.map((e, i) => (
              <li key={i} className="flex gap-3">
                <span className="grid size-6 shrink-0 place-items-center rounded-full bg-marque-doux text-xs font-semibold text-marque">{i + 1}</span>
                <span>{e}</span>
              </li>
            ))}
          </ol></Proposee>}
        </div>
      </section>

      {/* Annexes */}
      <section id="r-annexes" className="scroll-mt-32 saut-page space-y-8">
        <h2><Lib k="annexes" /></h2>
        <div className="space-y-4">
          <h3>A. <Lib k="methode" /></h3>
          <p>{L("methode_texte", { v: f.version_referentiel })}</p>
          <h4 className="text-sm font-semibold"><Lib k="echelle_gravite" /></h4>
          <Tableau entetes={[L("gravite"), ""]} classes={["whitespace-nowrap", "text-texte-2"]} lignes={r.gravites.map((g) => [<Gravite g={g.niveau} />, g.definition])} />
          <h4 className="text-sm font-semibold"><Lib k="echelle_maturite" /></h4>
          <Tableau entetes={[L("maturite"), ""]} classes={["whitespace-nowrap font-medium", "text-texte-2"]} lignes={r.maturites.map((m) => [`${m.niveau}. ${m.libelle}`, m.definition])} />
          <p className="text-xs text-texte-3 italic">{L("regle_maturite")}</p>
        </div>
        <div className="space-y-3">
          <h3>B. <Lib k="liste" /></h3>
          <Tableau entetes={[L("ref"), L("ecran"), L("critere"), L("constat"), L("gravite")]} classes={["font-mono text-xs whitespace-nowrap", "", "font-mono text-xs whitespace-nowrap", "", "whitespace-nowrap"]}
            lignes={tries.map((p) => [p.ref, p.ecran, <span title={p.critere_libelle}>{p.critere ?? "—"}</span>, p.constat, <Gravite g={p.gravite} />])} />
        </div>
        {detailles && (
          <div className="space-y-3">
            <h3>C. <Lib k="detail_constats" /></h3>
            <p className="text-sm text-texte-2 italic"><Lib k="detail_constats_intro" long /></p>
            <Tableau entetes={[L("ref"), L("critere"), L("justification"), L("recommandation")]} classes={["font-mono text-xs whitespace-nowrap", "text-sm", "text-sm", "text-sm"]}
              lignes={tries.map((p) => [
                p.ref,
                p.critere ? <span title={p.critere}>{p.critere_libelle || p.critere}</span> : "—",
                p.justification || "—",
                p.recommandation ? <>{p.recommandation}{p.type_reco && <span className="mt-1 block text-xs text-texte-3">{p.type_reco}</span>}</> : "—",
              ])} />
          </div>
        )}
        {f.points_forts.length > 0 && (
          <div className="space-y-3">
            <h3>{detailles ? "D" : "C"}. <Lib k="points_forts_releves" /></h3>
            <Tableau entetes={[L("ref"), L("ecran"), L("constat")]} classes={["font-mono text-xs whitespace-nowrap", "", ""]}
              lignes={f.points_forts.map((p) => [p.ref, p.ecran, p.constat])} />
          </div>
        )}
      </section>
    </article>
    </Edition.Provider>
  );
}

function ARedigerL({ texte }: { texte: string }) {
  return <span className="a-rediger">{texte}</span>;
}
