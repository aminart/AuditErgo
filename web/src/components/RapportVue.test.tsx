import { renderToStaticMarkup } from "react-dom/server";
import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import RapportVue from "./RapportVue";
import type { Rapport } from "../types";
import donnees from "../test/rapport.json";

const rapport = (autre: Partial<Rapport> = {}): Rapport => ({ ...(donnees as unknown as Rapport), ...autre });

describe("Rapport en mode édition", () => {
  it("les titres, intertitres et informations de la page de titre se corrigent", async () => {
    const modifier = vi.fn();
    render(<RapportVue r={rapport()} edition modifier={modifier} />);

    const titre = screen.getByRole("textbox", { name: "Synthèse générale" });
    await userEvent.clear(titre);
    await userEvent.type(titre, "Ce qu'il faut retenir");
    fireEvent.blur(titre);
    expect(modifier).toHaveBeenCalledWith("libelles.s1", "Ce qu'il faut retenir");

    const produit = screen.getByRole("textbox", { name: "Produit / interface" });
    expect(produit).toHaveValue("Boutique en ligne");
    await userEvent.type(produit, " v2");
    fireEvent.blur(produit);
    expect(modifier).toHaveBeenCalledWith("contexte.produit", "Boutique en ligne v2");
  });

  it("impact, effort et thématiques traitées se choisissent ; les parties s'ajoutent et se suppriment", async () => {
    const modifier = vi.fn();
    const r = rapport();
    render(<RapportVue r={r} edition modifier={modifier} />);

    await userEvent.selectOptions(screen.getAllByRole("combobox", { name: "Impact" })[0], "modere");
    expect(modifier).toHaveBeenCalledWith("recommandations.0.impact", "modere");
    await userEvent.click(screen.getAllByRole("checkbox", { name: r.themes[1].titre })[0]);
    expect(modifier).toHaveBeenCalledWith("recommandations.0.themes", [...r.recommandations[0].themes, 1].filter((x, i, a) => a.indexOf(x) === i));
    await userEvent.click(screen.getByRole("button", { name: "Ajouter un quick win" }));
    expect(modifier).toHaveBeenCalledWith("quick_wins", "", "ajouter");
    await userEvent.click(screen.getByRole("button", { name: `Supprimer : ${r.recommandations[1].titre}` }));
    expect(modifier).toHaveBeenCalledWith("recommandations.1", undefined, "supprimer");
    expect(screen.getByRole("button", { name: `Monter : ${r.recommandations[0].titre}` })).toBeDisabled();
  });
});

describe("Propositions de l'IA après une mise à jour", () => {
  const avecPropositions = () => rapport({ propositions: { resume: "Ancien résumé." }, nouveaux: ["suites.0"] });

  it("chaque passage réécrit s'accepte ou se refuse, l'ancienne version reste consultable", async () => {
    const modifier = vi.fn();
    render(<RapportVue r={avecPropositions()} modifier={modifier} />);
    expect(screen.getByText("Mis à jour par l'IA")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Voir l'ancienne version" }));
    expect(screen.getByText("Ancien résumé.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Garder l'ancienne version" }));
    expect(modifier).toHaveBeenCalledWith("resume", undefined, "refuser");
    await userEvent.click(screen.getByRole("button", { name: "Accepter" }));
    expect(modifier).toHaveBeenCalledWith("resume", undefined, "accepter");
    await userEvent.click(screen.getByRole("button", { name: "Retirer" }));
    expect(modifier).toHaveBeenCalledWith("suites.0", undefined, "refuser");
  });

  it("le rendu exporté ne montre ni propositions ni champs de saisie", () => {
    const html = renderToStaticMarkup(<RapportVue r={avecPropositions()} edition exporte />);
    expect(html).not.toContain("Mis à jour par l&#x27;IA");
    expect(html).not.toContain("<textarea");
    expect(html).toContain("data-sommaire");
    expect(html).toContain("révèle des faiblesses dans le paiement");
  });
});
