"""Page « Guide de réalisation et interprétation API 20E » (contenu pédagogique).

Contenu rédigé d'après la notice technique bioMérieux API 20E (réf. 07584D,
2002/10, consultée en ligne) et la page de référence
https://microbiologie-clinique.com/API.html. Les illustrations (dossier assets/)
sont des SCHÉMAS ORIGINAUX générés par make_guide_images.py : aucune image du
site de référence n'est copiée (ses conditions d'utilisation ne prévoient pas
de réutilisation libre) ; des liens vers les sources sont fournis à la place.
"""
import os

import streamlit as st

from engine import (
    ALL_20_TESTS,
    EXTENDED_CODE_NOTE,
    GROUPS,
    compute_extended_profile,
    compute_profile,
    extended_last_digit_table,
    load_database,
    rank_by_concordance,
    search_exact_by_code,
)

ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")

SOURCE_PAGE = "https://microbiologie-clinique.com/API.html"
SOURCE_NOTICE = "https://faculty.fiu.edu/~makemson/MCB3020Lab/API20eInstructions.pdf"

READING_ROWS = [
    # test, réaction / enzyme, substrat, négatif, positif, remarque
    ("ONPG", "β-galactosidase", "2-nitrophényl-βD-galactopyranoside", "incolore", "jaune", "(1) Un jaune très pâle est positif."),
    ("ADH", "Arginine dihydrolase", "L-arginine", "jaune", "rouge / orangé", "(2) Orangé après 36-48 h = négatif. Sous huile."),
    ("LDC", "Lysine décarboxylase", "L-lysine", "jaune", "rouge / orangé", "(2) Sous huile."),
    ("ODC", "Ornithine décarboxylase", "L-ornithine", "jaune", "rouge / orangé", "(2) Sous huile."),
    ("CIT", "Utilisation du citrate", "citrate trisodique", "vert pâle / jaune", "bleu-vert / bleu", "(3) Lecture dans la cupule (aérobie). Tube + cupule remplis."),
    ("H2S", "Production d'H2S", "thiosulfate de sodium", "incolore / grisâtre", "dépôt noir / fin liseré", "Sous huile."),
    ("URE", "Uréase", "urée", "jaune", "rouge / orangé", "(2) Sous huile."),
    ("TDA", "Tryptophane désaminase", "L-tryptophane", "jaune", "marron-rougeâtre", "Réactif TDA, lecture immédiate."),
    ("IND", "Production d'indole", "L-tryptophane", "incolore / vert pâle / jaune", "rose", "Réactif JAMES, lecture immédiate ; à lire en dernier."),
    ("VP", "Production d'acétoïne", "pyruvate de sodium", "incolore", "rose / rouge", "(5) Rose pâle après 10 min = négatif. Tube + cupule remplis."),
    ("GEL", "Gélatinase", "gélatine (origine bovine)", "pas de diffusion", "diffusion du pigment noir", "Tube + cupule remplis."),
    ("GLU", "Fermentation / oxydation du glucose", "D-glucose", "bleu / bleu-vert", "jaune / jaune grisâtre", "(4) Fermentation : bas du tube ; oxydation : cupule."),
    ("MAN", "Fermentation / oxydation du mannitol", "D-mannitol", "bleu / bleu-vert", "jaune", "(4)"),
    ("INO", "Fermentation / oxydation de l'inositol", "inositol", "bleu / bleu-vert", "jaune", "(4)"),
    ("SOR", "Fermentation / oxydation du sorbitol", "D-sorbitol", "bleu / bleu-vert", "jaune", "(4)"),
    ("RHA", "Fermentation / oxydation du rhamnose", "L-rhamnose", "bleu / bleu-vert", "jaune", "(4)"),
    ("SAC", "Fermentation / oxydation du saccharose", "D-saccharose", "bleu / bleu-vert", "jaune", "(4)"),
    ("MEL", "Fermentation / oxydation du mélibiose", "D-mélibiose", "bleu / bleu-vert", "jaune", "(4)"),
    ("AMY", "Fermentation / oxydation de l'amygdaline", "amygdaline", "bleu / bleu-vert", "jaune", "(4)"),
    ("ARA", "Fermentation / oxydation de l'arabinose", "L-arabinose", "bleu / bleu-vert", "jaune", "(4)"),
    ("OX", "Cytochrome-oxydase (21e test)", "réactif oxydase (notice du réactif)", "voir notice du réactif", "voir notice du réactif", "Test à part, hors galerie."),
]

SUPP_ROWS = [
    ("NO2", "Réduction des nitrates en nitrites", "NIT 1 + NIT 2 dans la cupule GLU, 2-5 min", "jaune", "rouge"),
    ("N2", "Réduction des nitrates en azote gazeux", "Zn (2-3 mg) dans la cupule GLU si NO2 négatif, 5 min", "orangé-rouge", "reste jaune"),
    ("MOB", "Mobilité", "API M Medium ou microscope", "immobile", "mobile"),
    ("McC", "Croissance sur MacConkey", "gélose MacConkey", "absence de culture", "présence de culture"),
    ("OF-F", "Fermentation du glucose", "API OF Medium sous huile minérale", "vert", "jaune"),
    ("OF-O", "Oxydation du glucose", "API OF Medium exposé à l'air", "vert", "jaune"),
]


def _img(name, caption):
    path = os.path.join(ASSETS, name)
    if os.path.exists(path):
        st.image(path, caption=caption)
    else:
        st.warning(f"Illustration manquante ({name}) : lancer `python3 make_guide_images.py`.")


def render_guide():
    st.subheader("Guide de réalisation et interprétation API 20E")
    st.caption(
        "Guide pédagogique d'après la notice bioMérieux API 20E (réf. 07584D) et la page de référence "
        "microbiologie-clinique.com. Il ne remplace pas la notice du lot utilisé : en cas de divergence, "
        "la notice du fabricant fait foi."
    )
    st.info(
        "**Illustrations** : schémas originaux dessinés pour cette application (ni photographies, ni images "
        "copiées d'un site). Les teintes sont indicatives. Les photographies de référence se consultent sur le site "
        f"source : [{SOURCE_PAGE}]({SOURCE_PAGE}) (images non intégrées ici : droits réservés, réutilisation non "
        "autorisée explicitement)."
    )
    _img("03_etapes.png", "Figure 1 — Schéma original : étapes de réalisation d'une galerie API 20E, de la colonie au code numérique.")

    with st.expander("1. Principe de la galerie", expanded=True):
        st.write(
            "La galerie API 20E est une bande de **20 microtubes** contenant des substrats déshydratés. "
            "L'inoculation avec une suspension bactérienne reconstitue les milieux. Pendant l'incubation, le "
            "métabolisme provoque des **changements de couleur spontanés ou révélés par des réactifs**. "
            "Les réactions sont lues avec le tableau de lecture ; l'identification s'obtient à partir du "
            "**profil numérique** (20 tests, plus l'oxydase comme 21e test). Elle s'applique aux "
            "*Enterobacteriaceae* et aux bacilles à Gram négatif non fastidieux, à partir d'une **culture pure**."
        )
        _img("01_galerie_structure.png", "Figure 2 — Schéma original : les 20 microtubes (tube + cupule), regroupés par 3, avec la valeur 1-2-4 de chaque test.")

    with st.expander("2. Matériel nécessaire"):
        st.markdown(
            "- Galerie API 20E et boîte d'incubation (fond + couvercle)\n"
            "- Milieu de suspension : API NaCl 0,85 % (5 mL) ou tube de 5 mL d'eau physiologique / eau distillée stérile, sans additif\n"
            "- Pipettes ou PSIpettes (pipettes Pasteur stériles)\n"
            "- Huile minérale / huile de paraffine stérile\n"
            "- Réactifs : **TDA**, **JAMES** (indole), **VP 1 + VP 2**, **NIT 1 + NIT 2**, **Zn**, réactif de l'**oxydase**\n"
            "- Pour les tests complémentaires : API M Medium, API OF Medium, gélose MacConkey\n"
            "- Catalogue Analytique ou logiciel d'identification (apiweb™) ; marqueur pour identifier la boîte"
        )

    with st.expander("3. Préparation de la suspension (0,5 McFarland)"):
        st.markdown(
            "1. Prélever **une colonie bien isolée** d'une culture pure jeune (18-24 h).\n"
            "2. L'émulsionner soigneusement dans 5 mL de milieu de suspension stérile pour obtenir une "
            "suspension **homogène**. Le site de référence indique une turbidité de **0,5 McFarland**.\n"
            "3. **Utiliser la suspension immédiatement** après préparation.\n"
            "4. Si un *Vibrio* est suspecté (espèces le plus souvent halophiles) : suspendre dans API NaCl 0,85 %."
        )
        st.caption(
            "Remarque : la notice bioMérieux consultée décrit la suspension homogène d'une colonie isolée et ne cite pas "
            "explicitement la valeur 0,5 McFarland ; cette valeur provient de la page de référence du site."
        )

    with st.expander("4. Préparation de la boîte d'incubation"):
        st.markdown(
            "1. Réunir le fond et le couvercle de la boîte d'incubation.\n"
            "2. Répartir environ **5 mL d'eau distillée ou déminéralisée** (sans additif libérant des gaz) dans les "
            "alvéoles pour créer une **atmosphère humide**.\n"
            "3. Inscrire la référence de la souche (patient / souche, date, initiales) sur la **languette** de la boîte, "
            "**pas sur le couvercle** (qui peut être déplacé).\n"
            "4. Sortir la galerie de son emballage et la déposer dans la boîte."
        )

    with st.expander("5. Inoculation des cupules"):
        st.markdown(
            "Avec la même pipette :\n"
            "- remplir **le tube ET la cupule** des tests **CIT, VP et GEL** ;\n"
            "- remplir **uniquement le tube** (pas la cupule) de tous les autres tests."
        )
    with st.expander("6. Cupules nécessitant l'huile de paraffine (anaérobiose)"):
        st.markdown(
            "Créer l'**anaérobiose** dans les tests **ADH, LDC, ODC, H2S et URE** en remplissant **leur cupule "
            "d'huile minérale / de paraffine** (surcouche). Refermer ensuite la boîte d'incubation."
        )
        _img("02_inoculation.png", "Figure 3 — Schéma original : tests remplis (tube + cupule) et tests recouverts d'huile (ADH, LDC, ODC, H2S, URE).")

    with st.expander("7. Conditions et durée d'incubation"):
        st.markdown(
            "- Incuber à **36 °C ± 2 °C** (le site de référence indique 37 °C) pendant **18 à 24 heures**, boîte fermée.\n"
            "- Après incubation, noter d'abord toutes les **réactions spontanées**.\n"
            "- Si **moins de 3 tests sont positifs** (GLU compris) avant l'ajout des réactifs : **réincuber 24 h (± 2 h)** "
            "sans ajouter de réactif, puis révéler les tests."
        )

    with st.expander("8. Réactifs à ajouter après incubation (TDA, IND, VP, NIT 1 / NIT 2)"):
        st.markdown(
            "| Test | Réactif | Lecture |\n|---|---|---|\n"
            "| **TDA** | 1 goutte de réactif TDA | brun-rougeâtre immédiat = positif |\n"
            "| **IND** | 1 goutte de réactif JAMES | rose sur toute la cupule = positif |\n"
            "| **VP** | 1 goutte de VP 1 puis 1 goutte de VP 2 | attendre **au moins 10 minutes** ; rose/rouge = positif, rose très pâle = négatif |\n"
            "| **NO2** | 1 goutte de NIT 1 + 1 goutte de NIT 2 dans la cupule GLU | 2-5 min ; rouge = positif |\n"
            "| **N2** | si NO2 négatif (jaune) : 2-3 mg de Zn dans la cupule GLU | 5 min ; reste jaune = N2 positif ; orangé-rouge = négatif |\n"
        )
        st.warning(
            "L'**indole** et les **nitrates** se lisent **en dernier** : leurs réactions libèrent des produits gazeux qui "
            "gênent la lecture des autres tests. Ne pas remettre le couvercle après l'ajout du réactif d'indole."
        )
        _img("06_reactifs.png", "Figure 4 — Schéma original : ordre et délais d'ajout des réactifs (TDA, VP, IND, NIT/Zn).")

    with st.expander("9. Lecture de chaque test biochimique"):
        st.dataframe(
            [
                {"Test": r[0], "Réaction / enzyme": r[1], "Substrat": r[2], "Négatif": r[3], "Positif": r[4], "Remarques": r[5]}
                for r in READING_ROWS
            ],
            
            hide_index=True,
        )
        st.caption("Notes de la notice : (1) jaune très pâle = positif ; (2) orangé à 36-48 h = négatif ; (3) lecture dans la cupule ; "
                   "(4) fermentation en bas du tube, oxydation dans la cupule ; (5) rose très pâle après 10 min = négatif.")

    with st.expander("10. Interprétation des résultats positifs et négatifs"):
        st.markdown(
            "- **Positif (+)** : la couleur du tableau de lecture dans la colonne « positif ». **Négatif (−)** : la couleur de la colonne « négatif ».\n"
            "- **Sucres (GLU à ARA)** : bleu/bleu-vert = négatif ; jaune = positif. Une teinte intermédiaire (vert-jaune) est à relire avec attention et à confronter à la notice.\n"
            "- **Décarboxylases / ADH / URE** : jaune = négatif ; rouge-orangé = positif. Un orangé à 36-48 h doit être considéré comme **négatif**.\n"
            "- **H2S** : seul un dépôt noir ou un fin liseré noir est positif. **GEL** : diffusion du pigment noir = positif.\n"
            "- **CIT** : se lit dans la cupule ; bleu-vert/bleu = positif.\n"
            "- **Résultat douteux** : dans cette application, saisir « V » ou « ? » (jamais transformé en + ou −) ; refaire ou compléter le test si nécessaire.\n"
            "- Un profil n'est interprétable qu'avec une **culture pure** et en tenant compte de l'origine du prélèvement, de la morphologie des colonies, de la coloration de Gram et de l'oxydase."
        )

    with st.expander("11. Tableau des couleurs de chaque réaction"):
        _img("04_couleurs_20_tests.png", "Figure 5 — Schéma original : teintes indicatives négatives et positives des 20 tests (d'après le tableau de lecture de la notice).")
        st.markdown("**Tests complémentaires facultatifs**")
        st.dataframe(
            [{"Test": r[0], "Réaction": r[1], "Réalisation": r[2], "Négatif": r[3], "Positif": r[4]} for r in SUPP_ROWS],
            
            hide_index=True,
        )
        _img("05_couleurs_complementaires.png", "Figure 6 — Schéma original : teintes indicatives des tests complémentaires NO2, N2, OF-F et OF-O.")

    with st.expander("12. Calcul du code numérique par groupes"):
        st.markdown(
            "Les 20 tests sont répartis en **7 groupes de 3** (le 7e en comprend 2 : AMY, ARA). Dans chaque groupe, les tests valent "
            "**1, 2 et 4**. On additionne les valeurs des tests positifs du groupe : cela donne **un chiffre par groupe**, soit un "
            "**code à 7 chiffres**."
        )
        st.table(
            [
                {"Groupe": i, "Test valant 1": g[0], "Test valant 2": g[1], "Test valant 4": g[2] if len(g) > 2 else "—"}
                for i, g in enumerate(GROUPS, start=1)
            ]
        )
        st.markdown("**Deux codes à ne pas confondre**")
        c1, c2 = st.columns(2)
        with c1:
            st.markdown(
                "##### Code API 20E à 7 chiffres\nCalculé **uniquement avec les 20 tests**. Dernier groupe : AMY (1) + ARA (2) → "
                "dernier chiffre de **0 à 3**."
            )
        with c2:
            st.markdown(
                "##### Code étendu de l'application\nDernier groupe : AMY (1) + ARA (2) + **OX (4)** → dernier chiffre de **0 à 7**."
            )
        st.table(
            [
                {
                    "Dernier chiffre": r["digit"],
                    "AMY (1)": r["AMY"],
                    "ARA (2)": r["ARA"],
                    "OX (4)": r["OX"],
                    "Code officiel (20 tests)": "possible" if r["digit"] <= 3 else "impossible",
                }
                for r in extended_last_digit_table()
            ]
        )
        st.caption(EXTENDED_CODE_NOTE)

    with st.expander("13. Exemple complet d'interprétation d'une galerie"):
        example = {t: "-" for t in ALL_20_TESTS}
        for t in ("ONPG", "LDC", "ODC", "IND", "GLU", "MAN", "SOR", "RHA", "MEL", "ARA"):
            example[t] = "+"
        official = compute_profile(example)
        ext_neg = compute_extended_profile(example, "-")
        ext_pos = compute_extended_profile(example, "+")
        st.markdown(
            "**Exemple pédagogique** (profil fictif de bacille à Gram négatif, culture pure ; les résultats ci-dessous sont des "
            "réactions saisies, pas une donnée de la base) :"
        )
        _img("07_exemple_galerie.png", "Figure 7 — Schéma original : galerie de l'exemple, couleurs positives/négatives et chiffres de chaque groupe.")
        st.markdown(
            f"- Tests positifs : {', '.join(t for t in ALL_20_TESTS if example[t] == '+')}\n"
            f"- Tests négatifs : {', '.join(t for t in ALL_20_TESTS if example[t] == '-')}\n"
            f"- **Code API 20E à 7 chiffres (20 tests) : `{official['code']}`**\n"
            f"- Code étendu de l'application avec **OX négative** : `{ext_neg['code']}` (dernier chiffre 2 = ARA 2 + OX 0)\n"
            f"- Code étendu avec **OX positive** : `{ext_pos['code']}` (dernier chiffre 6 = ARA 2 + OX 4)"
        )
        db = load_database()
        _, exact = search_exact_by_code(official["code"], db, ox="-")
        top = rank_by_concordance(example, db, top_n=5, ox="-")
        st.markdown("**Recherche dans la base de l'application, avec OX négative** (calculée à l'instant, non figée) :")
        st.write(
            f"{len(exact)} espèce(s) sans contradiction franche : "
            + (", ".join(m["entry"]["species"] for m in exact) if exact else "aucune")
        )
        st.table(
            [
                {
                    "Espèce": c["species"],
                    "Score API (20 tests)": f"{c['score']} %",
                    "OX documenté": f"{c['ox']['reference_pct']} %",
                    "Concordance OX": c["ox"]["status"],
                    "Contradictoires": c["n_contradictory_api"],
                    "Indéterminés": c["n_indeterminate_api"],
                }
                for c in top
            ]
        )
        st.caption(
            "Interprétation : le score est un indice de concordance avec les pourcentages du tableau d'identification, pas une "
            "probabilité d'identification officielle. Si plusieurs espèces restent proches, réaliser les tests complémentaires "
            "(NO2/N2, MOB, McC, OF-O, OF-F) et confirmer avec apiweb™ ou le Catalogue Analytique."
        )

    with st.expander("Sources, droits et sécurité"):
        st.markdown(
            f"- Page de référence : [{SOURCE_PAGE}]({SOURCE_PAGE}) (galerie, protocole, photographies positives/négatives : voir ce site pour les images).\n"
            f"- Notice bioMérieux API 20E réf. 07584D (2002/10) : [{SOURCE_NOTICE}]({SOURCE_NOTICE}).\n"
            "- Les conditions d'utilisation du site de référence réservent les droits sur ses contenus ; ses images ne sont donc pas reproduites ici.\n"
            "- Manipuler toutes les cultures et galeries inoculées comme **potentiellement infectieuses** (techniques aseptiques, équipement de protection, élimination conforme à la réglementation du laboratoire).\n"
            "- Salmonella / Shigella identifiées : confirmation sérologique nécessaire (notice)."
        )
