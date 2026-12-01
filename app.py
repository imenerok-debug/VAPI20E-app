import json
import os
import io

import numpy as np
from PIL import Image, ImageOps

import streamlit as st

from engine import (
    ALL_20_TESTS,
    EXTENDED_CODE_LABEL,
    EXTENDED_CODE_NOTE,
    OFFICIAL_CODE_LABEL,
    SUPPLEMENTARY_KEYS,
    SUPPLEMENTARY_LABELS,
    SUPPLEMENTARY_NAMES,
    SUPPLEMENTARY_PROCEDURES,
    check_database,
    compute_extended_profile,
    compute_profile,
    decode_code,
    decode_extended_code,
    extended_last_digit_table,
    load_database,
    rank_by_concordance,
    search_exact_by_code,
    supplementary_counts,
    supplementary_infos,
    supplementary_warnings,
    normalize_supplementary,
)
from guide_page import render_guide

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

st.set_page_config(page_title="API 20E - Aide à l'identification", page_icon="🧫", layout="wide")

st.markdown(
    """
    <style>
      .block-container {padding-top: 1.6rem; max-width: 1250px;}
      h1 {font-size: 1.9rem !important;}
      .api-banner {background:#0b3c5d; color:#fff; padding:0.7rem 1.1rem; border-radius:8px; margin-bottom:0.8rem;}
      .api-banner span {opacity:.85; font-size:.9rem;}
      .badge {display:inline-block; padding:1px 9px; border-radius:10px; font-size:.82rem; font-weight:600; margin-right:4px;}
      .b-pos {background:#d1fae5; color:#065f46;} .b-neg {background:#dbeafe; color:#1e3a8a;}
      .b-nr {background:#e5e7eb; color:#374151;} .b-ind {background:#fef3c7; color:#92400e;}
      .b-contra {background:#fee2e2; color:#991b1b;}
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_data
def _load():
    return load_database()


DATABASE = _load()

DISCLAIMER = (
    "Cet outil est une aide à l'identification basée sur les données du document API 20E "
    "fourni (Fiche-technique-API-20E.pdf, bioMérieux, API 20E V4.1, 07584J - 2010/05). "
    "Il ne remplace pas le logiciel apiweb™, le Catalogue Analytique bioMérieux, ni la "
    "validation microbiologique par le laboratoire.\n\n"
    "Une culture pure et des résultats biochimiques correctement interprétés sont nécessaires. "
    "Le score affiché est un indice de concordance, pas une probabilité officielle d'identification."
)

RESULT_BADGE = {
    "+": '<span class="badge b-pos">+ Positif</span>',
    "-": '<span class="badge b-neg">− Négatif</span>',
    "?": '<span class="badge b-nr">? Non réalisé</span>',
    "V": '<span class="badge b-ind">V Variable</span>',
}
STATUS_LABELS = {
    "compatible_strict": "✅ Compatible",
    "incompatible": "❌ Contradiction",
    "indetermine": "⚠️ Indéterminé",
    "non_realise": "⚪ Non réalisé",
    "non_disponible": "ℹ️ Donnée non disponible",
}
RESULT_WORD = {"+": "positif", "-": "négatif", "?": "non réalisé"}

PAGES = [
    "Accueil",
    "Identification (réactions)",
    "Lecture assistée par photo",
    "Code numérique",
    "Tests complémentaires",
    "Base de données",
    "Guide de réalisation et interprétation API 20E",
    "Catalogue des galeries",
]


def footer():
    st.divider()
    st.caption(DISCLAIMER)
    st.caption(
        f"Base de données extraite du Tableau d'Identification du PDF fourni — {len(DATABASE)} profils de référence "
        "chargés (voir la page « Base de données » pour le détail et les contrôles de cohérence)."
    )


# ---------------------------------------------------------------------------
# État partagé des tests complémentaires (conservé d'une page à l'autre)
# ---------------------------------------------------------------------------

def get_supp():
    if "supp_values" not in st.session_state:
        st.session_state["supp_values"] = {k: "?" for k in SUPPLEMENTARY_KEYS}
    return st.session_state["supp_values"]


def supp_radio(key, prefix, label=None, help_text=None):
    options = ["+", "-", "?"]
    stored = get_supp()[key]
    value = st.radio(
        label or SUPPLEMENTARY_LABELS[key],
        options,
        index=options.index(stored),
        horizontal=True,
        key=f"{prefix}_{key}",
        help=help_text or SUPPLEMENTARY_NAMES[key],
    )
    get_supp()[key] = value
    return value


def supp_form(prefix, include_ox=True, title="Tests complémentaires facultatifs (NO2, N2, MOB, McC, OF-O, OF-F)"):
    keys = [k for k in SUPPLEMENTARY_KEYS if include_ox or k != "OX"]
    others = [k for k in keys if k != "OX"]
    with st.expander(title, expanded=False):
        st.caption("'?' = non réalisé : le test n'a aucun effet sur l'identification ni sur le classement.")
        cols = st.columns(3)
        for i, k in enumerate(others):
            with cols[i % 3]:
                supp_radio(k, prefix)
        for w in supplementary_warnings(get_supp()):
            st.warning(w)


def reset_all():
    for k in list(st.session_state.keys()):
        if k.split("_")[0] in ("id", "code", "sp") or k in ("supp_values", "id_done"):
            st.session_state.pop(k, None)


# ---------------------------------------------------------------------------
# Affichages
# ---------------------------------------------------------------------------

def show_legend():
    st.markdown(
        '<span class="badge b-pos">+ Positif</span><span class="badge b-neg">− Négatif</span>'
        '<span class="badge b-nr">? Non réalisé (sans effet)</span>'
        '<span class="badge b-ind">Indéterminé (pourcentage intermédiaire)</span>'
        '<span class="badge b-contra">Contradiction franche (0 % / 100 % à l\'opposé)</span>',
        unsafe_allow_html=True,
    )


def show_code_panel(official, extended, ox_value):
    """Affiche séparément le code officiel (20 tests) et le code étendu de l'application."""
    c1, c2 = st.columns(2)
    with c1:
        st.markdown(f"##### {OFFICIAL_CODE_LABEL}")
        if official["fully_determined"]:
            st.metric("Code officiel", official["code"], help="Calculé uniquement avec les 20 tests ; dernier chiffre de 0 à 3.")
        else:
            st.warning("Profil non entièrement déterminé (test saisi 'V' ou '?') : plage de chiffres ci-dessous, rien n'est deviné.")
    with c2:
        st.markdown(f"##### {EXTENDED_CODE_LABEL}")
        if extended is not None and extended["fully_determined"]:
            st.metric("Code étendu (application)", extended["code"], help="Dernier groupe AMY (1) + ARA (2) + OX (4) ; dernier chiffre de 0 à 7.")
        elif ox_value == "?":
            st.info("OX non réalisée : le dernier chiffre du code étendu ne peut pas être déterminé.")
        else:
            st.warning("Code étendu non déterminé (au moins un test du dernier groupe est incertain).")
    with st.expander("Comprendre les deux codes"):
        st.write(EXTENDED_CODE_NOTE)
        st.table(
            [
                {"Dernier chiffre": r["digit"], "AMY (1)": r["AMY"], "ARA (2)": r["ARA"], "OX (4)": r["OX"],
                 "Possible dans le code officiel": "oui" if r["digit"] <= 3 else "non"}
                for r in extended_last_digit_table()
            ]
        )
    rows = []
    for i, g in enumerate(official["groups"], start=1):
        rows.append(
            {
                "Groupe": i,
                "Tests": " / ".join(g["tests"]),
                "Positifs saisis": ", ".join(g["positive_tests"]) or "—",
                "Indéterminés (V/?)": ", ".join(g["undetermined_tests"]) or "—",
                "Chiffre": g["value"] if g["value"] is not None else f"{g['min_value']}–{g['max_value']} (incertain)",
            }
        )
    with st.expander("Détail du calcul par groupe (code officiel, 20 tests)"):
        st.table(rows)


def show_supp_table(infos, only_performed=True):
    rows = []
    for k in SUPPLEMENTARY_KEYS:
        i = infos[k]
        if only_performed and i["status"] == "non_realise":
            continue
        ref = "donnée non disponible" if i["reference_pct"] is None else f"{i['reference_pct']} %"
        rows.append(
            {
                "Test": SUPPLEMENTARY_LABELS[k],
                "Saisi": RESULT_WORD[i["user"]],
                "% documenté": ref,
                "Concordance": STATUS_LABELS[i["status"]],
            }
        )
    if rows:
        st.table(rows)


def show_species_card(entry, extra_caption=None, match=None):
    with st.container(border=True):
        st.markdown(f"### {entry['species']}")
        st.caption(f"Source : {entry.get('source_document')} — {entry.get('source')} — {entry.get('source_pages')}")
        if extra_caption:
            st.write(extra_caption)
        if match is not None and match["n_supp_performed"]:
            st.markdown("**Tests complémentaires renseignés**")
            show_supp_table(match["supplementary"])
        with st.expander("Détail des 20 tests du profil (pourcentages documentés dans le PDF)"):
            st.json({k: entry.get(k) for k in ALL_20_TESTS})
        with st.expander("Tests complémentaires documentés (OX, NO2, N2, MOB, McC, OF-O, OF-F)"):
            st.json(
                {
                    SUPPLEMENTARY_LABELS[k] + " (%)": (entry.get(k) if entry.get(k) is not None else "donnée non disponible")
                    for k in SUPPLEMENTARY_KEYS
                }
            )


def show_exact_matches(matches, n_excluded):
    if n_excluded:
        st.info(f"{n_excluded} espèce(s) écartée(s) pour contradiction franche avec un test complémentaire renseigné.")
    if matches:
        st.success(f"{len(matches)} espèce(s) sans aucune contradiction franche avec ce profil et les tests complémentaires renseignés.")
        for m in matches:
            extra = f"{len(m['indeterminate_tests'])} test(s) sur 20 non tranché(s) par le document (pourcentage intermédiaire)."
            show_species_card(m["entry"], extra_caption=extra, match=m)
    else:
        st.warning("Aucune espèce sans contradiction franche : voir le classement ci-dessous.")


def show_ranking(top, supp, n_demoted=0):
    st.caption(
        "Indice de concordance avec les données du document : moyenne, sur les tests scorables, de P/100 (saisi '+') ou "
        "(100-P)/100 (saisi '-'), où P est le pourcentage documenté. Ce n'est PAS une probabilité d'identification officielle. "
        "Le score ne porte que sur les 20 tests API ; les tests complémentaires sont un critère à part, pris en compte "
        "uniquement s'ils sont renseignés, et ils ne masquent pas une contradiction biochimique."
    )
    performed = [SUPPLEMENTARY_LABELS[k] for k in SUPPLEMENTARY_KEYS if supp[k] != "?"]
    if performed:
        st.caption("Tests complémentaires pris en compte : " + ", ".join(f"{SUPPLEMENTARY_LABELS[k]} {supp[k]}" for k in SUPPLEMENTARY_KEYS if supp[k] != "?"))
        if n_demoted:
            st.info(f"{n_demoted} espèce(s) reléguée(s) en fin de classement pour contradiction franche avec un test complémentaire.")
    if not top:
        st.warning("Aucune espèce classable (aucun test scorable saisi).")
        return
    best = top[0]["score"]
    if len([c for c in top if best - c["score"] <= 5]) > 1:
        st.info("Plusieurs identifications sont compatibles ; des tests complémentaires peuvent être nécessaires.")
    for rank, c in enumerate(top, start=1):
        with st.container(border=True):
            flag = "  ❌ contradiction avec un test complémentaire" if c.get("supp_demoted") else ""
            st.markdown(f"**{rank}. {c['species']}**{flag}  ·  {c['scored_tests']} tests scorables")
            st.progress(max(0.0, min(c["score"], 100.0)) / 100, text=f"Score API (20 tests) : {c['score']} %")
            m1, m2, m3, m4 = st.columns(4)
            ox = c["ox"]
            m1.metric("OX documenté", f"{ox['reference_pct']} %" if ox["reference_pct"] is not None else "donnée non disponible")
            m2.metric("Concordance OX", STATUS_LABELS[ox["status"]])
            m3.metric("Tests API contradictoires", c["n_contradictory_api"])
            m4.metric("Tests API indéterminés", c["n_indeterminate_api"])
            st.caption(ox["interpretation"])
            if c["n_supp_performed"]:
                st.markdown(
                    f"Tests complémentaires renseignés : **{c['n_supp_performed']}** — compatibles : {c['n_supp_compatible']}, "
                    f"contradictoires : {c['n_supp_contradictory']}, indéterminés : {c['n_supp_indeterminate']}, "
                    f"données non disponibles : {c['n_supp_unavailable']}."
                )
                with st.expander("Détail des tests complémentaires"):
                    show_supp_table(c["supplementary"])
            contra = [r for r in c["rows"] if r.get("strict_status") == "incompatible"]
            if contra:
                st.error(
                    "Contradictions franches sur les 20 tests : "
                    + ", ".join(f"{r['test']} (saisi {r['user_result']}, référence {r['reference_pct']} %)" for r in contra)
                )
            with st.expander("Détail test par test"):
                st.table(
                    [
                        {
                            "Test": r["test"],
                            "Saisi": r["user_result"],
                            "% référence": "donnée non disponible" if r["reference_pct"] is None else r["reference_pct"],
                            "Interprétation": r["interpretation"],
                        }
                        for r in c["rows"]
                    ]
                )


# ---------------------------------------------------------------------------
# Navigation
# ---------------------------------------------------------------------------
st.sidebar.markdown("### 🧫 API 20E")
page = st.sidebar.radio("Navigation", PAGES)
st.sidebar.divider()
st.sidebar.caption(f"{len(DATABASE)} profils de référence")
st.sidebar.button("Réinitialiser toutes les saisies", on_click=reset_all)

st.markdown(
    '<div class="api-banner"><b>API 20E — aide à l\'identification</b><br>'
    "<span>Entérobactéries et bacilles à Gram négatif non fastidieux · données du Tableau d'Identification bioMérieux</span></div>",
    unsafe_allow_html=True,
)

# ---------------------------------------------------------------------------
if page == "Accueil":
    st.write(
        "Cet outil aide à l'identification des *Enterobacteriaceae* et autres bacilles à Gram négatif non fastidieux "
        "à partir des résultats de la galerie API 20E, en s'appuyant exclusivement sur les données extraites de la notice "
        "technique bioMérieux fournie."
    )
    c1, c2, c3 = st.columns(3)
    with c1:
        st.markdown("#### 1. Identification")
        st.write("Saisissez les 20 tests (+ / − / V / ?) et l'oxydase : codes, espèces compatibles, contradictions.")
    with c2:
        st.markdown("#### 2. Code numérique")
        st.write("Vous avez déjà un code ? Recherche par code officiel à 7 chiffres ou par code étendu (AMY/ARA/OX).")
    with c3:
        st.markdown("#### 3. Tests complémentaires")
        st.write("OX, NO2, N2, MOB, McC, OF-O, OF-F : facultatifs ; un test non réalisé ne pénalise jamais.")
    c4, c5 = st.columns(2)
    with c4:
        st.markdown("#### 4. Base de données")
        st.write("Consultation des 102 profils, couverture des tests complémentaires, contrôles de cohérence.")
    with c5:
        st.markdown("#### 5. Guide illustré")
        st.write("Réalisation, lecture et interprétation de la galerie, calcul du code, exemple complet.")
    st.markdown("**Légende des résultats**")
    show_legend()
    st.warning(
        "**Deux codes distincts.** Le *code API 20E à 7 chiffres* est calculé uniquement avec les 20 tests (dernier chiffre 0-3). "
        "Le *code étendu de l'application* ajoute l'oxydase (poids 4) au dernier groupe (dernier chiffre 0-7). "
        "Le code étendu n'est pas présenté comme le code officiel du fabricant."
    )
    footer()

elif page == "Identification (réactions)":
    st.subheader("Identification à partir des réactions")
    st.caption(
        "'+' / '-' : résultat observé. 'V' : réaction variable/ambiguë. '?' : non déterminé / non réalisé. "
        "Les valeurs 'V' et '?' ne sont jamais transformées en + ou -."
    )
    results = {}
    for i in range(0, len(ALL_20_TESTS), 4):
        cols = st.columns(4)
        for col, test in zip(cols, ALL_20_TESTS[i: i + 4]):
            with col:
                results[test] = st.radio(test, ["+", "-", "V", "?"], index=1, horizontal=True, key=f"id_{test}")
    st.markdown("---")
    ox = supp_radio("OX", "id", label="OX (oxydase, 21e test)")
    st.caption("OX : saisie indépendante des 20 tests. '?' = non réalisée : aucune espèce n'est pénalisée.")
    supp_form("id")
    b1, b2 = st.columns([1, 5])
    if b1.button("CALCULER", type="primary"):
        st.session_state["id_done"] = True
    b2.button("Effacer les résultats", on_click=lambda: st.session_state.pop("id_done", None))

    if st.session_state.get("id_done"):
        supp = normalize_supplementary(get_supp())
        official = compute_profile(results)
        extended = compute_extended_profile(results, ox)
        st.markdown("### Codes numériques")
        show_code_panel(official, extended, ox)
        st.markdown("---")
        st.markdown("### A. Espèces sans contradiction franche")
        if official["fully_determined"]:
            _, matches = search_exact_by_code(official["code"], DATABASE, supplementary=supp)
            _, base_matches = search_exact_by_code(official["code"], DATABASE)
            show_exact_matches(matches, len(base_matches) - len(matches))
        else:
            st.info("Renseignez '+' ou '-' pour tous les tests afin de lancer la recherche par code complet ; le classement B reste disponible.")
        st.markdown("---")
        st.markdown("### B. Classement — espèces les plus compatibles et contradictions")
        full = rank_by_concordance(results, DATABASE, top_n=None, supplementary=supp)
        show_ranking(full[:10], supp, n_demoted=sum(1 for c in full if c["supp_demoted"]))
    footer()

elif page == "Lecture assistée par photo":
    st.subheader("Lecture assistée d'une galerie API 20E à partir d'une photo")
    st.info(
        "Cette version est une assistance à la lecture : elle repère les zones colorées et affiche les échantillons, "
        "mais ne décide pas seule du caractère positif ou négatif. Chaque réaction doit être confirmée par l'opérateur."
    )
    ref_path = os.path.join(BASE_DIR, "assets", "reference_visuelle_E_coli.png")
    with st.expander("Référence visuelle E. coli fournie", expanded=False):
        if os.path.exists(ref_path):
            st.image(ref_path, caption="Photo de référence visuelle E. coli — le code complet et la lecture validée doivent encore être confirmés.", use_container_width=True)
        st.caption("Cette image sert de repère visuel uniquement. Elle n'est pas utilisée comme vérité terrain automatisée tant que les 20 réactions et le code officiel complet ne sont pas confirmés.")
    uploaded = st.file_uploader("Importer une photo de la galerie API 20E", type=["jpg", "jpeg", "png", "webp"])
    if uploaded is not None:
        try:
            image = Image.open(io.BytesIO(uploaded.getvalue())).convert("RGB")
            image = ImageOps.exif_transpose(image)
            arr = np.asarray(image)
            h, w = arr.shape[:2]
            st.image(image, caption=f"Image importée — {w} × {h} pixels", use_container_width=True)
            st.markdown("#### 1. Calibrage des positions")
            st.caption("Ajustez les zones pour que les centres tombent au milieu des cupules. La galerie API 20E comporte 10 cupules avant l'espace central et 10 après.")
            c1, c2, c3 = st.columns(3)
            with c1:
                y_ratio = st.slider("Hauteur des centres", 0.0, 1.0, 0.52, 0.01)
                radius = st.slider("Taille de la zone analysée", 3, 18, 8)
            with c2:
                left_start = st.slider("Début segment gauche", 0.0, 0.5, 0.045, 0.005)
                left_end = st.slider("Fin segment gauche", 0.2, 0.65, 0.485, 0.005)
            with c3:
                right_start = st.slider("Début segment droit", 0.35, 0.8, 0.555, 0.005)
                right_end = st.slider("Fin segment droit", 0.6, 1.0, 0.965, 0.005)
            tests = ALL_20_TESTS
            xs = list(np.linspace(left_start, left_end, 10)) + list(np.linspace(right_start, right_end, 10))
            centers = [(int(x * w), int(y_ratio * h)) for x in xs]
            samples = []
            for cx, cy in centers:
                x0, x1 = max(0, cx-radius), min(w, cx+radius+1)
                y0, y1 = max(0, cy-radius), min(h, cy+radius+1)
                patch = arr[y0:y1, x0:x1]
                med = np.median(patch.reshape(-1, 3), axis=0).astype(int)
                samples.append(tuple(int(v) for v in med))
            st.markdown("#### 2. Réactions à confirmer")
            st.caption("Les pastilles montrent la couleur moyenne médiane échantillonnée. Elles ne constituent pas une interprétation biochimique automatique.")
            results = {}
            for start in range(0, 20, 4):
                cols = st.columns(4)
                for col, idx in zip(cols, range(start, min(start+4, 20))):
                    test = tests[idx]
                    rgb = samples[idx]
                    with col:
                        st.markdown(
                            f'<div style="display:flex;align-items:center;gap:8px;margin-bottom:4px;">'
                            f'<div style="width:25px;height:25px;border:1px solid #777;border-radius:5px;background:rgb{rgb};"></div>'
                            f'<b>{test}</b><small style="color:gray">RGB {rgb}</small></div>',
                            unsafe_allow_html=True,
                        )
                        results[test] = st.radio(
                            f"Lecture {test}", ["?", "+", "-", "V"], index=0,
                            horizontal=True, key=f"photo_{test}", label_visibility="collapsed",
                            help="Confirmez la réaction selon la notice API 20E et les réactifs ajoutés."
                        )
            st.markdown("#### 3. Réactifs et tests complémentaires")
            st.caption("L'oxydase reste indépendante du code officiel API 20E.")
            ox = st.radio("Oxydase (OX)", ["?", "+", "-"], horizontal=True, key="photo_OX")
            if st.button("Calculer après confirmation des réactions", type="primary", key="photo_compute"):
                st.session_state["photo_done"] = True
                st.session_state["photo_results"] = results
                st.session_state["photo_ox"] = ox
            if st.session_state.get("photo_done"):
                confirmed = st.session_state.get("photo_results", {})
                photo_ox = st.session_state.get("photo_ox", "?")
                official = compute_profile(confirmed)
                extended = compute_extended_profile(confirmed, photo_ox)
                st.markdown("### Résultat du calcul")
                show_code_panel(official, extended, photo_ox)
                if official["fully_determined"]:
                    st.success(f"Code officiel API 20E calculé : {official['code']}")
                    _, matches = search_exact_by_code(official["code"], DATABASE, supplementary=normalize_supplementary({**get_supp(), "OX": photo_ox}))
                    _, base_matches = search_exact_by_code(official["code"], DATABASE)
                    if matches:
                        st.markdown("#### Espèces associées au code dans la base")
                        show_exact_matches(matches, len(base_matches)-len(matches))
                    else:
                        st.warning("Aucun profil exact correspondant à ce code n'est disponible dans la base intégrée.")
                else:
                    st.warning("Code complet non calculable : au moins une réaction est indéterminée ou variable. Complétez la lecture avant l'identification par code.")
                st.markdown("#### Classement indicatif des profils compatibles")
                ranking = rank_by_concordance(confirmed, DATABASE, top_n=10, supplementary=normalize_supplementary({**get_supp(), "OX": photo_ox}))
                show_ranking(ranking, normalize_supplementary({**get_supp(), "OX": photo_ox}), n_demoted=sum(1 for x in ranking if x.get("supp_demoted")))
                st.warning("Résultat à valider biologiquement. Une photo seule ne permet pas de confirmer l'identification : vérifier la culture pure, les réactions, les réactifs et les caractères complémentaires.")
        except Exception as exc:
            st.error(f"Impossible de lire cette image : {exc}")
    else:
        st.caption("Formats acceptés : JPG, JPEG, PNG et WEBP. Privilégiez une photo prise de face, avec les 20 cupules visibles, sans reflet ni fiche masquant la galerie.")
    footer()

elif page == "Code numérique":
    st.subheader("Recherche à partir d'un code numérique")
    mode = st.radio(
        "Type de code",
        ["Code API 20E à 7 chiffres (20 tests)", "Code étendu de l'application (AMY / ARA / OX)"],
        key="code_mode",
    )
    extended = mode.startswith("Code étendu")
    if extended:
        st.info(
            "Code étendu : le dernier chiffre (0 à 7) additionne AMY (1), ARA (2) et OX (4). L'oxydase est donc lue dans le code. "
            "Ce n'est pas le code officiel du fabricant."
        )
    else:
        st.info("Code officiel : 7 chiffres, dernier chiffre de 0 à 3 (AMY 1 + ARA 2). L'oxydase est saisie séparément.")
    code = st.text_input("Code à 7 chiffres", max_chars=7, placeholder="ex : 7044552", key="code_text")
    if not extended:
        supp_radio("OX", "code", label="OX (oxydase, 21e test)")
    supp_form("code", include_ox=False)

    if code:
        try:
            if len(code) != 7 or not code.isdigit():
                raise ValueError("Le code doit comporter exactement 7 chiffres.")
            supp_all = dict(get_supp())
            if extended:
                reactions, code_ox = decode_extended_code(code)
                supp_all["OX"] = code_ox
            else:
                reactions = decode_code(code, extended=False)[0]
            supp = normalize_supplementary(supp_all)
            ox_used = supp["OX"]
            _, matches = search_exact_by_code(code, DATABASE, extended=extended, supplementary=supp)
            _, base_matches = search_exact_by_code(code, DATABASE, extended=extended)
            official = compute_profile(reactions)
            ext_profile = compute_extended_profile(reactions, ox_used)

            st.markdown("### Code décodé")
            show_code_panel(official, ext_profile, ox_used)
            decoded_rows = [{"Test": t, "Résultat décodé": RESULT_WORD[reactions[t]]} for t in ALL_20_TESTS]
            decoded_rows.append(
                {"Test": "OX", "Résultat décodé": RESULT_WORD[ox_used] + (" (lu dans le code étendu)" if extended else "")}
            )
            with st.expander("Réactions décodées à partir du code"):
                st.table(decoded_rows)
            st.markdown("### A. Correspondances")
            show_exact_matches(matches, len(base_matches) - len(matches))
            st.markdown("---")
            st.markdown("### B. Classement — espèces les plus compatibles et contradictions")
            full = rank_by_concordance(reactions, DATABASE, top_n=None, supplementary=supp)
            show_ranking(full[:10], supp, n_demoted=sum(1 for c in full if c["supp_demoted"]))
        except ValueError as e:
            st.error(str(e))
            if not extended and len(code) == 7 and code.isdigit():
                try:
                    decode_extended_code(code)
                    st.info(
                        "Ce code est valide comme **code étendu de l'application** (dernier chiffre 4 à 7 = OX positive). "
                        "Choisissez « Code étendu » ci-dessus."
                    )
                except ValueError:
                    pass
    else:
        st.caption("Saisissez un code à 7 chiffres : les résultats s'affichent immédiatement.")
    footer()

elif page == "Tests complémentaires":
    st.subheader("Tests complémentaires facultatifs")
    st.write(
        "Ces tests sont indépendants du code à 7 chiffres. Renseignez ceux que vous avez réalisés : ils sont utilisés "
        "dans les pages « Identification » et « Code numérique ». **Un test non réalisé ('?') ne pénalise jamais "
        "l'identification et ne modifie pas le classement.**"
    )
    show_legend()
    cov = check_database(DATABASE)["supplementary_coverage"]
    cols = st.columns(2)
    for i, k in enumerate(SUPPLEMENTARY_KEYS):
        with cols[i % 2]:
            with st.container(border=True):
                st.markdown(f"**{SUPPLEMENTARY_LABELS[k]} — {SUPPLEMENTARY_NAMES[k]}**")
                st.caption(SUPPLEMENTARY_PROCEDURES[k])
                supp_radio(k, "sp")
                if cov[k] < len(DATABASE):
                    st.caption(f"Données documentées pour {cov[k]}/{len(DATABASE)} espèces ; sinon « donnée non disponible ».")
                else:
                    st.caption(f"Pourcentages documentés pour les {len(DATABASE)} espèces de la base.")
    for w in supplementary_warnings(get_supp()):
        st.warning(w)
    supp = normalize_supplementary(get_supp())
    n_perf = sum(1 for v in supp.values() if v != "?")
    st.markdown("### Aperçu")
    if n_perf == 0:
        st.info("Aucun test complémentaire renseigné : l'identification n'est pas modifiée.")
    else:
        compat = [
            e["species"]
            for e in DATABASE
            if supplementary_counts(supplementary_infos(e, supp))["n_supp_contradictory"] == 0
        ]
        st.write(
            f"{n_perf} test(s) renseigné(s). **{len(compat)} espèce(s) sur {len(DATABASE)}** n'ont aucune contradiction "
            "franche avec ces seuls résultats."
        )
        with st.expander("Voir ces espèces"):
            st.write(", ".join(sorted(compat)))
    st.button("Réinitialiser toutes les saisies", on_click=reset_all, key="reset_sp")
    footer()

elif page == "Base de données":
    st.subheader("Base de données — consultation et vérification")
    tab1, tab2, tab3, tab4, tab5 = st.tabs(
        ["Recherche", "Tests complémentaires", "Cohérence", "Rapport d'extraction", "Rapport de validation"]
    )
    with tab1:
        query = st.text_input("Rechercher une espèce, un profil", placeholder="ex : Escherichia coli, Proteus, Salmonella...")
        if query:
            found = [e for e in DATABASE if query.lower() in e["species"].lower()]
            st.write(f"{len(found)} résultat(s)")
            for e in found:
                show_species_card(e)
        else:
            st.write(f"**{len(DATABASE)} profils dans la base.** Espèces disponibles :")
            st.write(", ".join(sorted(e["species"] for e in DATABASE)))
    with tab2:
        st.caption("Pourcentages de positivité documentés (aucune valeur n'est inventée : « donnée non disponible » si absente).")
        st.dataframe(
            [
                {
                    "Espèce": e["species"],
                    **{
                        SUPPLEMENTARY_LABELS[k]: (e.get(k) if e.get(k) is not None else "donnée non disponible")
                        for k in SUPPLEMENTARY_KEYS
                    },
                }
                for e in DATABASE
            ],
            
            hide_index=True,
        )
    with tab3:
        rep = check_database(DATABASE)
        c1, c2, c3 = st.columns(3)
        c1.metric("Espèces", rep["n_species"])
        c2.metric("Doublons", len(rep["duplicates"]))
        c3.metric("Valeurs invalides / manquantes", len(rep["invalid_values"]) + len(rep["missing_keys"]))
        st.write("Couverture des tests complémentaires :", {SUPPLEMENTARY_LABELS[k]: v for k, v in rep["supplementary_coverage"].items()})
        if rep["warnings"]:
            st.markdown("**Indicateurs de vigilance** (à vérifier dans la source ; aucune valeur n'a été modifiée) :")
            for w in rep["warnings"]:
                st.warning(w)
        else:
            st.success("Aucun indicateur de vigilance.")
    with tab4:
        st.caption("Généré par data/build_database.py à partir de data/raw_table_full.txt (extrait du PDF via pdftotext -layout).")
        try:
            with open(os.path.join(BASE_DIR, "data", "extraction_report.json"), encoding="utf-8") as f:
                st.json(json.load(f))
        except FileNotFoundError:
            st.write("Rapport non trouvé — lancer `python3 data/build_database.py`.")
    with tab5:
        st.caption("Généré par validate_database.py")
        try:
            with open(os.path.join(BASE_DIR, "data", "validation_report.txt"), encoding="utf-8") as f:
                st.code(f.read(), language=None)
        except FileNotFoundError:
            st.write("Rapport non trouvé — lancer `python3 validate_database.py`.")
    footer()

elif page == "Guide de réalisation et interprétation API 20E":
    render_guide()
    footer()

else:
    st.subheader("Catalogue des galeries d’identification")
    st.info(
        "Le catalogue recense les systèmes cités dans le projet. Une galerie n’est utilisable "
        "pour une identification que lorsque sa notice, sa logique de lecture et sa base de profils "
        "ont été documentées et validées. Aucune donnée de profil n’est extrapolée depuis API 20E."
    )
    try:
        with open(os.path.join(BASE_DIR, "data", "gallery_catalog.json"), encoding="utf-8") as f:
            galleries = json.load(f)
    except (OSError, json.JSONDecodeError):
        galleries = []
    available = [g for g in galleries if g.get("database_available")]
    pending = [g for g in galleries if not g.get("database_available")]
    st.metric("Galeries recensées", len(galleries))
    st.metric("Galeries avec base de profils intégrée", len(available))
    st.markdown("#### Systèmes recensés")
    st.dataframe(
        [{"Galerie": g["name"], "Cible indiquée": g["target"], "Système": g["method"],
          "État": g["status"]} for g in galleries],
        hide_index=True, use_container_width=True
    )
    st.markdown("#### Règles de développement")
    st.markdown(
        "- Chaque galerie aura son propre moteur : tests, ordre de lecture, calcul éventuel du code et règles d’interprétation.\\n"
        "- Les galeries API 50 CH ne seront pas traitées comme des codes API 20E à sept chiffres.\\n"
        "- Les profils absents d’une source fiable resteront marqués « non documentés » ; aucun pourcentage ne sera inventé.\\n"
        "- Les résultats seront présentés comme une aide à l’identification, à confirmer avec la notice du fabricant et les examens complémentaires."
    )
    st.warning(
        "À ce stade, seule la galerie API 20E possède une base de profils intégrée dans cette version. "
        "Les autres entrées sont un inventaire de développement, pas des modules d’identification opérationnels."
    )
    footer()
