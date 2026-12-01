"""
Moteur de calcul et de comparaison pour l'outil d'aide à l'identification API 20E.

Toutes les règles de calcul du profil sont issues de la notice
(Fiche-technique-API-20E.pdf, paragraphe "Interprétation" / "Détermination du
profil numérique"). La base de référence (data/api20e_database.json) contient
des POURCENTAGES de positivité par test et par espèce, tels que publiés dans
le Tableau d'Identification du PDF — ce ne sont PAS des profils numériques
discrets par espèce. Aucune règle arbitraire (ex. "≥50% = positif") n'est
utilisée pour transformer ces pourcentages en un profil numérique fabriqué :
voir plus bas pourquoi, et comment la recherche par code est traitée en
conséquence.
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(HERE, "data", "api20e_database.json")

# Les 20 tests biochimiques de la galerie API 20E, regroupés par 3 exactement
# comme décrit dans la notice (valeurs 1 / 2 / 4 par position dans le groupe).
# Le dernier groupe ne comporte que 2 tests (AMY=1, ARA=2).
GROUPS = [
    ["ONPG", "ADH", "LDC"],
    ["ODC", "CIT", "H2S"],
    ["URE", "TDA", "IND"],
    ["VP", "GEL", "GLU"],
    ["MAN", "INO", "SOR"],
    ["RHA", "SAC", "MEL"],
    ["AMY", "ARA"],
]
GROUP_WEIGHTS = [1, 2, 4]

ALL_20_TESTS = [t for g in GROUPS for t in g]

VALID_INPUT_VALUES = ("+", "-", "V", "?")

# Tests complémentaires mentionnés explicitement dans la notice. Les
# pourcentages de positivité pour OX / NO2 / N2 / MOB / McC / OF-O / OF-F
# SONT également présents dans le Tableau d'Identification du PDF et sont
# donc disponibles dans la base (voir entry["OX"], entry["NO2"], etc.),
# contrairement à la version précédente de cet outil.
COMPLEMENTARY_TESTS = {
    "NO2/N2": "Réduction des nitrates en nitrites (NO2) et en azote (N2) : ajouter NIT 1 + NIT 2 (+ Zn si besoin) dans le tube GLU.",
    "MOB": "Mobilité : inoculer une ampoule d'API M Medium.",
    "McC": "Culture sur gélose de MacConkey : ensemencer un milieu de Mac Conkey.",
    "OF-O": "Oxydation du glucose : inoculer une ampoule d'API OF Medium.",
    "OF-F": "Fermentation du glucose : inoculer une ampoule d'API OF Medium.",
}
# OX (oxydase) est le 21e test, indépendant du profil à 7 chiffres (cf. notice,
# "Mode opératoire" / "Test oxydase").


# ---------------------------------------------------------------------------
# Deux codes numériques, explicitement distincts
# ---------------------------------------------------------------------------
# 1) CODE OFFICIEL API 20E à 7 chiffres : calculé UNIQUEMENT à partir des
#    20 tests de la galerie (GROUPS). Le dernier groupe est AMY (1) / ARA (2),
#    donc le dernier chiffre est compris entre 0 et 3.
# 2) CODE ÉTENDU de l'application : le dernier groupe est AMY (1) / ARA (2) /
#    OX (4), donc le dernier chiffre est compris entre 0 et 7. C'est un codage
#    propre à cette application, présenté comme tel.
EXTENDED_LAST_GROUP = ["AMY", "ARA", "OX"]
EXTENDED_GROUPS = GROUPS[:-1] + [EXTENDED_LAST_GROUP]

OFFICIAL_CODE_LABEL = "Code API 20E à 7 chiffres (20 tests uniquement)"
EXTENDED_CODE_LABEL = "Code étendu de l'application (dernier groupe AMY / ARA / OX)"
EXTENDED_CODE_NOTE = (
    "Le code étendu est un codage propre à cette application : son dernier groupe "
    "additionne AMY (1), ARA (2) et OX (4), donc son dernier chiffre va de 0 à 7. "
    "Il ne doit pas être présenté comme le code officiel du fabricant. Le code "
    "officiel à 7 chiffres est calculé uniquement avec les 20 tests (dernier "
    "chiffre de 0 à 3). Pour toute identification officielle, se référer au "
    "logiciel apiweb™ et au Catalogue Analytique bioMérieux (la notice API 20E "
    "réf. 07584D indique que l'oxydase est le 21e test, de valeur 4 si positive)."
)

# Tests complémentaires facultatifs (clés de la base JSON -> libellé affiché).
SUPPLEMENTARY_KEYS = ["OX", "NO2", "N2", "MOB", "McC", "OF_O", "OF_F"]
SUPPLEMENTARY_LABELS = {
    "OX": "OX",
    "NO2": "NO2",
    "N2": "N2",
    "MOB": "MOB",
    "McC": "McC",
    "OF_O": "OF-O",
    "OF_F": "OF-F",
}
SUPPLEMENTARY_NAMES = {
    "OX": "Oxydase (cytochrome-oxydase)",
    "NO2": "Réduction des nitrates en nitrites (NO2)",
    "N2": "Production d'azote (N2)",
    "MOB": "Mobilité",
    "McC": "Croissance sur gélose MacConkey",
    "OF_O": "Oxydation du glucose (milieu OF, à l'air)",
    "OF_F": "Fermentation du glucose (milieu OF, sous huile)",
}
SUPPLEMENTARY_PROCEDURES = {
    "OX": "Test oxydase réalisé selon la notice du réactif ; résultat à reporter sur la fiche (21e test).",
    "NO2": "Ajouter 1 goutte de NIT 1 et 1 goutte de NIT 2 dans la cupule GLU ; lire après 2 à 5 minutes (rouge = positif).",
    "N2": "Si NO2 est négatif (jaune), ajouter 2 à 3 mg de réactif Zn dans la cupule GLU ; après 5 minutes, "
          "jaune = N2 positif, orangé-rouge = négatif.",
    "MOB": "Ampoule d'API M Medium ou examen microscopique (mobile = positif).",
    "McC": "Stries sur gélose MacConkey (présence de culture = positif).",
    "OF_O": "Ampoule d'API OF Medium exposée à l'air : virage au jaune = oxydation (positif).",
    "OF_F": "Ampoule d'API OF Medium sous huile minérale : virage au jaune = fermentation (positif).",
}


def load_database():
    with open(DB_PATH, encoding="utf-8") as f:
        return json.load(f)


# ---------------------------------------------------------------------------
# Calcul du profil numérique à partir des résultats saisis par l'utilisateur
# ---------------------------------------------------------------------------

def _profile_from_groups(groups_list, results):
    """
    results : dict {test_name: '+' | '-' | 'V' | '?'} pour les 20 tests de
    ALL_20_TESTS.

    Retourne un dict :
      {
        "code": str ou None,              # code à 7 chiffres si totalement déterminé, sinon None
        "fully_determined": bool,
        "groups": [                       # détail par groupe, dans l'ordre
          {
            "tests": [...],
            "positive_tests": [...],      # tests saisis '+'
            "undetermined_tests": [...],  # tests saisis 'V' ou '?'
            "value": int ou None,         # chiffre si déterminé
            "min_value": int,             # valeur minimale possible
            "max_value": int,             # valeur maximale possible
          },
          ...
        ],
      }

    Un test saisi 'V' ou '?' pour VOTRE isolat rend le chiffre du groupe
    correspondant indéterminé (il n'est PAS transformé arbitrairement en + ou
    en -) : le programme indique alors la plage de valeurs possibles plutôt
    que de deviner.
    """
    required = [t for g in groups_list for t in g]
    for t in required:
        if t not in results:
            raise ValueError(f"Résultat manquant pour le test {t}.")
        if results[t] not in VALID_INPUT_VALUES:
            raise ValueError(f"Valeur invalide pour {t} : {results[t]!r} (attendu + / - / V / ?).")

    groups_detail = []
    digits = []
    fully_determined = True

    for group in groups_list:
        weights = GROUP_WEIGHTS[: len(group)]
        positive_tests = []
        undetermined_tests = []
        certain_value = 0
        max_extra = 0
        for test, weight in zip(group, weights):
            r = results[test]
            if r == "+":
                positive_tests.append(test)
                certain_value += weight
            elif r == "-":
                pass
            else:  # 'V' ou '?'
                undetermined_tests.append(test)
                max_extra += weight

        min_value = certain_value
        max_value = certain_value + max_extra
        determined = min_value == max_value
        if not determined:
            fully_determined = False

        groups_detail.append(
            {
                "tests": group,
                "positive_tests": positive_tests,
                "undetermined_tests": undetermined_tests,
                "value": certain_value if determined else None,
                "min_value": min_value,
                "max_value": max_value,
            }
        )
        digits.append(certain_value if determined else None)

    code = "".join(str(d) for d in digits) if fully_determined else None

    return {"code": code, "fully_determined": fully_determined, "groups": groups_detail}


def compute_profile(results):
    """
    CODE OFFICIEL API 20E à 7 chiffres, calculé uniquement avec les 20 tests
    (dernier groupe AMY/ARA, dernier chiffre de 0 à 3). L'oxydase n'y entre pas.
    Voir _profile_from_groups pour le format du dictionnaire retourné.
    """
    return _profile_from_groups(GROUPS, results)


def compute_extended_profile(results, ox):
    """
    CODE ÉTENDU de l'application : identique au code officiel pour les 6 premiers
    groupes ; le dernier groupe additionne AMY (1), ARA (2) et OX (4), donc le
    dernier chiffre va de 0 à 7. OX '?' (non réalisée) rend le dernier chiffre
    indéterminé (plage affichée, jamais une valeur devinée).
    Retourne le même format que compute_profile.
    """
    ox = normalize_ox(ox)
    merged = dict(results)
    merged["OX"] = ox
    return _profile_from_groups(EXTENDED_GROUPS, merged)


def _decode(code, groups_list, last_digit_hint=None):
    code = code.strip()
    if len(code) != 7 or not code.isdigit():
        raise ValueError("Le code doit comporter exactement 7 chiffres.")

    reactions = {}
    for idx, (group, digit_char) in enumerate(zip(groups_list, code)):
        digit = int(digit_char)
        weights = GROUP_WEIGHTS[: len(group)]
        max_possible = sum(weights)
        if digit > max_possible:
            msg = (
                f"Chiffre {digit} invalide pour le groupe {'/'.join(group)} "
                f"(maximum possible : {max_possible})."
            )
            if last_digit_hint and idx == len(groups_list) - 1:
                msg += " " + last_digit_hint
            raise ValueError(msg)
        remaining = digit
        for test, weight in zip(reversed(group), reversed(weights)):
            if remaining >= weight:
                reactions[test] = "+"
                remaining -= weight
            else:
                reactions[test] = "-"
    return reactions


def decode_code_to_reactions(code):
    """
    Décode un code OFFICIEL à 7 chiffres en 20 réactions +/- selon la méthode
    EXACTE (inverse) décrite dans la notice : dans chaque groupe, la
    décomposition d'un chiffre en base {1,2,4} (ou {1,2} pour le dernier
    groupe AMY/ARA) est unique.

    Lève ValueError si le code n'est pas valide : chaque chiffre doit être
    compatible avec la somme maximale de son groupe (0-7 pour les 6 premiers
    groupes, 0-3 pour le dernier groupe AMY/ARA du code officiel).
    """
    return _decode(
        code,
        GROUPS,
        last_digit_hint=(
            "Un dernier chiffre de 4 à 7 n'existe que dans le code étendu de l'application "
            "(AMY/ARA/OX) : utilisez le mode « code étendu »."
        ),
    )


def decode_extended_code(code):
    """
    Décode un CODE ÉTENDU de l'application (dernier groupe AMY=1 / ARA=2 / OX=4,
    dernier chiffre 0-7). Retourne (reactions_20_tests, ox) avec ox '+' ou '-'.
    """
    reactions = _decode(code, EXTENDED_GROUPS)
    ox = reactions.pop("OX")
    return reactions, ox


def decode_code(code, extended=False):
    """Retourne (reactions_20_tests, ox) ; ox vaut None pour un code officiel."""
    if extended:
        return decode_extended_code(code)
    return decode_code_to_reactions(code), None


def extended_last_digit_table():
    """Tableau des 8 valeurs possibles du dernier chiffre du code étendu."""
    rows = []
    for d in range(8):
        r = _decode("000000" + str(d), EXTENDED_GROUPS)
        rows.append({"digit": d, "AMY": r["AMY"], "ARA": r["ARA"], "OX": r["OX"]})
    return rows


# ---------------------------------------------------------------------------
# Recherche par code : correspondance exacte (sans seuil arbitraire)
# ---------------------------------------------------------------------------

def _test_compatibility(reference_pct, expected_symbol):
    """
    Compare un pourcentage de référence documenté à une réaction attendue
    ('+' ou '-') SANS jamais transformer le pourcentage en profil discret via
    un seuil arbitraire. Trois issues possibles, explicites :
      - "compatible_strict" : le pourcentage documenté est à l'extrême
        (100% ou 0%) et ne contredit pas la réaction attendue.
      - "incompatible" : le pourcentage documenté est à l'extrême opposé
        (contradiction franche avec la réaction attendue).
      - "indetermine" : le pourcentage est intermédiaire (ni 0 ni 100) — le
        document montre une variabilité inter-souches réelle ; on ne peut ni
        confirmer ni infirmer sans deviner. Compte aussi pour une donnée
        absente (None).
    """
    if reference_pct is None:
        return "indetermine"
    if expected_symbol == "+":
        if reference_pct == 100:
            return "compatible_strict"
        if reference_pct == 0:
            return "incompatible"
        return "indetermine"
    else:  # expected_symbol == '-'
        if reference_pct == 0:
            return "compatible_strict"
        if reference_pct == 100:
            return "incompatible"
        return "indetermine"


# ---------------------------------------------------------------------------
# Tests complémentaires facultatifs (OX, NO2, N2, MOB, McC, OF-O, OF-F)
# ---------------------------------------------------------------------------
# Ils sont INDÉPENDANTS du profil officiel à 7 chiffres. Chacun est saisi
# '+', '-' ou '?' (non réalisé). Un test non réalisé n'a AUCUN effet. Le
# pourcentage de référence est celui de la base (entry[clé]) ; s'il est absent,
# le test est « donnée non disponible » (aucune valeur inventée). Aucun seuil
# arbitraire : seuls 0 % / 100 % à l'opposé donnent une contradiction.

VALID_OX_VALUES = ("+", "-", "?")
_OX_ALIASES = {"+": "+", "-": "-", "\u2212": "-", "\u2013": "-", "?": "?", "": "?"}
_SUPP_KEY_ALIASES = {"OF-O": "OF_O", "OF-F": "OF_F"}


def normalize_result(value, name="test"):
    """
    Normalise une saisie '+', '-' (le signe moins typographique '−' est accepté),
    '?' ou None (= non réalisé). Toute autre valeur lève ValueError.
    """
    if value is None:
        return "?"
    key = str(value).strip()
    if key in _OX_ALIASES:
        return _OX_ALIASES[key]
    raise ValueError(f"Valeur invalide pour {name} : {value!r} (attendu + / - / ?).")


def normalize_ox(ox):
    """Normalise la saisie OX ('+', '-', '?' ou None = non réalisée)."""
    return normalize_result(ox, "OX")


def normalize_supplementary(supplementary=None, ox=None):
    """
    Retourne un dict complet {OX, NO2, N2, MOB, McC, OF_O, OF_F} -> '+'/'-'/'?'.
    Les tests absents de l'entrée valent '?' (non réalisés). Les clés 'OF-O' et
    'OF-F' sont acceptées. Le paramètre ox (indépendant) renseigne OX ; s'il
    contredit supplementary['OX'], ValueError.
    """
    supp = {k: "?" for k in SUPPLEMENTARY_KEYS}
    for k, v in (supplementary or {}).items():
        key = _SUPP_KEY_ALIASES.get(k, k)
        if key not in supp:
            raise ValueError(f"Test complémentaire inconnu : {k!r}.")
        supp[key] = normalize_result(v, SUPPLEMENTARY_LABELS[key])
    o = normalize_ox(ox)
    if o != "?":
        if supp["OX"] not in ("?", o):
            raise ValueError("OX saisie en désaccord avec supplementary['OX'].")
        supp["OX"] = o
    return supp


def supp_compatibility(entry, key, value):
    """
    Concordance d'un test complémentaire saisi avec le pourcentage documenté.
    Retourne {"test", "user", "reference_pct", "status", "interpretation"} avec
    status : "compatible_strict" | "incompatible" | "indetermine" |
             "non_realise" | "non_disponible".
      '+' et 100 % -> compatible_strict ; '+' et 0 % -> incompatible
      '-' et 0 %   -> compatible_strict ; '-' et 100 % -> incompatible
      pourcentage intermédiaire -> indetermine
      '?' -> non_realise (aucune pénalité)
      donnée absente de la base -> non_disponible (rien n'est inventé)
    """
    label = SUPPLEMENTARY_LABELS[key]
    user = normalize_result(value, label)
    ref = entry.get(key)
    base = {"test": key, "user": user, "reference_pct": ref}
    if user == "?":
        return {
            **base,
            "status": "non_realise",
            "interpretation": f"{label} non réalisé : aucun effet sur la comparaison ni sur le classement.",
        }
    word = "positif" if user == "+" else "négatif"
    if ref is None:
        return {
            **base,
            "status": "non_disponible",
            "interpretation": f"{label} : donnée non disponible pour cette espèce (aucune valeur inventée).",
        }
    status = _test_compatibility(ref, user)
    if status == "compatible_strict":
        text = f"Compatible : {label} {word} et référence documentée à {ref} % de souches positives."
    elif status == "incompatible":
        text = (
            f"CONTRADICTION : {label} {word} alors que la référence documentée est de {ref} % "
            f"de souches positives."
        )
    else:
        text = (
            f"Indéterminé : {label} {word}, référence documentée intermédiaire ({ref} %) ; "
            f"ni confirmation, ni contradiction."
        )
    return {**base, "status": status, "interpretation": text}


def ox_compatibility(entry, ox):
    """Concordance de l'oxydase (cas particulier de supp_compatibility)."""
    return supp_compatibility(entry, "OX", normalize_ox(ox))


def supplementary_infos(entry, supp):
    """supp : dict complet (voir normalize_supplementary). Retourne {clé: info}."""
    return {k: supp_compatibility(entry, k, supp[k]) for k in SUPPLEMENTARY_KEYS}


def supplementary_counts(infos):
    """Compteurs sur les seuls tests complémentaires réellement renseignés."""
    performed = [i for i in infos.values() if i["status"] != "non_realise"]
    return {
        "n_supp_performed": len(performed),
        "n_supp_contradictory": sum(i["status"] == "incompatible" for i in performed),
        "n_supp_compatible": sum(i["status"] == "compatible_strict" for i in performed),
        "n_supp_indeterminate": sum(i["status"] == "indetermine" for i in performed),
        "n_supp_unavailable": sum(i["status"] == "non_disponible" for i in performed),
    }


def supplementary_warnings(supp):
    """Incohérences de saisie à signaler (sans rien modifier)."""
    supp = normalize_supplementary(supp)
    warnings = []
    if supp["NO2"] == "+" and supp["N2"] == "+":
        warnings.append(
            "NO2 et N2 sont tous deux positifs : selon la notice, le réactif Zn (test N2) "
            "n'est ajouté que si NO2 est négatif (cupule jaune). Vérifiez la saisie."
        )
    return warnings


# ---------------------------------------------------------------------------
# Recherche par code : correspondance exacte (sans seuil arbitraire)
# ---------------------------------------------------------------------------

def search_exact_by_code(code, database, ox=None, supplementary=None, extended=False):
    """
    Recherche les espèces dont AUCUN test parmi les 20 du profil n'est en
    contradiction franche (0%/100% à l'opposé) avec le code décodé. C'est la
    définition, EXPLICITE et documentée dans ce programme, de "correspondance
    exacte" utilisée ici — puisque la base source donne des statistiques
    (pourcentages), pas un profil unique par espèce, une correspondance
    exacte au sens strict ("le profil de l'espèce EST 7044552") n'existe pas
    dans ce tableau. Voir aussi rank_by_concordance() pour un classement
    quand aucune correspondance stricte n'est trouvée.

    extended=False : code OFFICIEL à 7 chiffres (dernier chiffre 0-3) ; l'OX
    éventuelle est fournie à part (paramètre ox).
    extended=True  : code ÉTENDU de l'application (dernier chiffre 0-7) ; l'OX
    est lue dans le code. Si ox ('+'/'-') est aussi fourni et diffère, ValueError.

    supplementary : dict facultatif {NO2, N2, MOB, McC, OF_O, OF_F, (OX)} ->
    '+'/'-'/'?'. Un test renseigné en contradiction franche (0 % / 100 % à
    l'opposé) EXCLUT l'espèce ; pourcentage intermédiaire : indéterminé, espèce
    conservée ; '?' : aucun effet.

    Retourne (reactions_20_tests, liste_de_résultats) où chaque résultat est
    {"entry":..., "incompatible_tests": [...], "indeterminate_tests": [...],
     "ox": {...}, "supplementary": {clé: info}, "n_supp_...": int}
    """
    reactions, code_ox = decode_code(code, extended=extended)
    if extended:
        given = normalize_ox(ox)
        if given != "?" and given != code_ox:
            raise ValueError(
                f"OX saisie ({given}) en désaccord avec le code étendu (OX {code_ox})."
            )
        ox = code_ox
    supp = normalize_supplementary(supplementary, ox)
    results = []
    for entry in database:
        incompatible = []
        indeterminate = []
        for test in ALL_20_TESTS:
            status = _test_compatibility(entry.get(test), reactions[test])
            if status == "incompatible":
                incompatible.append(test)
            elif status == "indetermine":
                indeterminate.append(test)
        infos = supplementary_infos(entry, supp)
        counts = supplementary_counts(infos)
        if not incompatible and counts["n_supp_contradictory"] == 0:
            results.append(
                {
                    "entry": entry,
                    "incompatible_tests": incompatible,
                    "indeterminate_tests": indeterminate,
                    "ox": infos["OX"],
                    "supplementary": infos,
                    **counts,
                }
            )
    return reactions, results


# ---------------------------------------------------------------------------
# Comparaison / score de concordance (méthode transparente, sans seuil de
# reclassification des pourcentages)
# ---------------------------------------------------------------------------

def compare_profile(results, entry, ox=None, supplementary=None):
    """
    Compare les résultats saisis (dict test -> '+'/'-'/'V'/'?') aux
    pourcentages de référence d'une entrée.

    Pour chaque test noté '+' ou '-' par l'utilisateur et documenté par un
    pourcentage P dans le PDF, la contribution au score est :
      - si utilisateur '+' : contribution = P / 100
      - si utilisateur '-' : contribution = (100 - P) / 100
    (P n'est JAMAIS reclassé en + ou - via un seuil : c'est la valeur
    documentée elle-même, utilisée directement et proportionnellement.)

    Le score final ("indice de concordance avec les données du document")
    est la moyenne de ces contributions sur les tests utilisables, en
    pourcentage. Ce n'est PAS une probabilité d'identification apiweb
    officielle.

    Les tests saisis 'V' ou '?', ou dont la référence est absente, ne sont
    PAS comptés dans le score (ni pour, ni contre) et sont listés à part.

    Paramètres ox et supplementary (tests complémentaires OX, NO2, N2, MOB, McC,
    OF_O, OF_F saisis '+' / '-' / '?') : ils N'ENTRENT PAS dans "score", qui
    reste strictement le score des 20 tests API. Leur concordance est rapportée
    séparément : clé "ox" (OX seule), clé "supplementary" (les 7 tests) et
    compteurs n_supp_performed / n_supp_contradictory / n_supp_compatible /
    n_supp_indeterminate / n_supp_unavailable (tests réellement renseignés
    uniquement ; '?' n'est jamais compté). Compteurs ajoutés (20 tests API uniquement) :
      - n_contradictory_api : contradictions franches (utilisateur '+' et
        référence 0 %, ou utilisateur '-' et référence 100 %) ;
      - n_indeterminate_api : tests ni confirmés ni contredits (pourcentage
        intermédiaire, résultat saisi 'V'/'?', ou référence absente).
    """
    supp = normalize_supplementary(supplementary, ox)
    rows = []
    n_contradictory_api = 0
    n_indeterminate_api = 0
    contributions = []

    for test in ALL_20_TESTS:
        user_result = results.get(test)
        ref_pct = entry.get(test)
        row = {"test": test, "user_result": user_result, "reference_pct": ref_pct}

        if ref_pct is None:
            row["status"] = "reference_indisponible"
            row["strict_status"] = "indetermine"
            n_indeterminate_api += 1
            row["interpretation"] = "Information non disponible dans le document fourni."
            rows.append(row)
            continue

        if user_result not in ("+", "-"):
            row["status"] = "non_scorable"
            row["strict_status"] = "indetermine"
            n_indeterminate_api += 1
            row["interpretation"] = (
                "Résultat saisi comme variable/inconnu ('V' ou '?') : non compté dans le score."
            )
            rows.append(row)
            continue

        strict = _test_compatibility(ref_pct, user_result)
        row["strict_status"] = strict
        if strict == "incompatible":
            n_contradictory_api += 1
        elif strict == "indetermine":
            n_indeterminate_api += 1

        contribution = (ref_pct / 100) if user_result == "+" else ((100 - ref_pct) / 100)
        contributions.append(contribution)
        row["contribution_pct"] = round(contribution * 100, 1)

        if 40 <= ref_pct <= 60:
            row["status"] = "peu_discriminant"
            row["interpretation"] = (
                f"Réaction {'positive' if user_result == '+' else 'négative'} documentée pour "
                f"{ref_pct}% des souches : test peu discriminant pour cette espèce (proche de 50%)."
            )
        elif contribution >= 0.9:
            row["status"] = "fortement_coherent"
            row["interpretation"] = (
                f"Réaction {'positive' if user_result == '+' else 'négative'} documentée pour "
                f"{ref_pct if user_result == '+' else 100 - ref_pct}% des souches équivalentes : "
                f"fortement cohérent avec votre résultat."
            )
        elif contribution <= 0.1:
            row["status"] = "fortement_contradictoire"
            row["interpretation"] = (
                f"Votre résultat ({user_result}) est en forte contradiction avec les données "
                f"documentées ({ref_pct}% de réactions positives pour cette espèce)."
            )
        else:
            row["status"] = "partiellement_coherent"
            row["interpretation"] = "Cohérence partielle avec les données documentées."

        rows.append(row)

    supp_infos = supplementary_infos(entry, supp)
    supp_counts = supplementary_counts(supp_infos)
    score = round(100 * sum(contributions) / len(contributions), 1) if contributions else None
    discordant_rows = [r for r in rows if r.get("status") == "fortement_contradictoire"]
    undetermined_rows = [r for r in rows if r.get("status") in ("non_scorable", "reference_indisponible")]

    return {
        "species": entry["species"],
        "rows": rows,
        "score": score,
        "scored_tests": len(contributions),
        "discordant_rows": discordant_rows,
        "undetermined_rows": undetermined_rows,
        "n_contradictory_api": n_contradictory_api,
        "n_indeterminate_api": n_indeterminate_api,
        "ox": supp_infos["OX"],
        "supplementary": supp_infos,
        **supp_counts,
        "source": entry.get("source"),
        "source_document": entry.get("source_document"),
        "source_pages": entry.get("source_pages"),
    }


def rank_by_concordance(results, database, top_n=10, ox=None, supplementary=None):
    """
    Classe les espèces par score de concordance des 20 tests API (décroissant).

    Paramètres ox / supplementary : critères COMPLÉMENTAIRES (OX, NO2, N2, MOB,
    McC, OF_O, OF_F), jamais fusionnés dans le score API, et pris en compte
    UNIQUEMENT s'ils sont réellement renseignés ('+' ou '-') :
      - aucun test complémentaire renseigné : classement strictement identique
        à celui sans ces tests (aucune pénalité) ;
      - clé de tri : (nombre de contradictions franches sur les tests
        complémentaires renseignés, -score API, -nombre de compatibilités
        strictes). Une espèce en contradiction franche (référence 0 % pour un
        résultat +, 100 % pour un résultat -) est donc reléguée après celles
        qui n'en ont pas (clé "supp_demoted" ; "ox_demoted" pour l'OX seule),
        mais reste listée avec sa contradiction ;
      - un pourcentage intermédiaire reste indéterminé : ni bonus ni pénalité ;
      - les tests complémentaires ne peuvent jamais remonter une espèce au-dessus
        d'une meilleure concordance API (la compatibilité ne départage que des
        scores API strictement égaux) ni masquer une contradiction sur les
        20 tests (n_contradictory_api est toujours fourni).
    top_n=None renvoie toutes les espèces classées.
    """
    supp = normalize_supplementary(supplementary, ox)
    scored = []
    for entry in database:
        comparison = compare_profile(results, entry, supplementary=supp)
        if comparison["score"] is not None:
            comparison["ox_demoted"] = comparison["ox"]["status"] == "incompatible"
            comparison["supp_demoted"] = comparison["n_supp_contradictory"] > 0
            scored.append(comparison)
    scored.sort(
        key=lambda c: (c["n_supp_contradictory"], -c["score"], -c["n_supp_compatible"])
    )
    return scored if top_n is None else scored[:top_n]


# ---------------------------------------------------------------------------
# Vérification de cohérence de la base (lecture seule : ne modifie rien)
# ---------------------------------------------------------------------------

def check_database(database):
    """
    Contrôle de cohérence en LECTURE SEULE : aucun pourcentage n'est corrigé ni
    complété. Retourne un dict :
      n_species, duplicates, missing_keys, invalid_values, nulls_by_column,
      supplementary_coverage {clé: nb d'espèces documentées},
      warnings (indicateurs de vigilance, à vérifier manuellement dans la
      source ; ils ne prouvent pas une erreur).
    """
    columns = ALL_20_TESTS + SUPPLEMENTARY_KEYS
    names = [e.get("species") for e in database]
    seen, dups = set(), []
    for n in names:
        if n in seen and n not in dups:
            dups.append(n)
        seen.add(n)
    missing = [(e.get("species"), c) for e in database for c in columns if c not in e]
    invalid = [
        (e.get("species"), c, e[c])
        for e in database
        for c in columns
        if c in e and e[c] is not None and not (isinstance(e[c], int) and 0 <= e[c] <= 100)
    ]
    nulls = {c: sum(1 for e in database if e.get(c) is None) for c in columns}
    coverage = {k: sum(1 for e in database if e.get(k) is not None) for k in SUPPLEMENTARY_KEYS}
    warnings = []
    for e in database:
        if e.get("NO2") is not None and e.get("N2") is not None and e["NO2"] + e["N2"] > 100:
            warnings.append(
                f"{e['species']} : NO2 ({e['NO2']} %) + N2 ({e['N2']} %) dépasse 100 % "
                f"(N2 ne se lit que si NO2 est négatif) — à vérifier dans la source."
            )
        if e.get("OF_F") is not None and e.get("OF_O") is not None and e["OF_F"] > e["OF_O"]:
            warnings.append(
                f"{e['species']} : OF-F ({e['OF_F']} %) supérieur à OF-O ({e['OF_O']} %) — à vérifier."
            )
    return {
        "n_species": len(database),
        "duplicates": dups,
        "missing_keys": missing,
        "invalid_values": invalid,
        "nulls_by_column": nulls,
        "supplementary_coverage": coverage,
        "warnings": warnings,
    }
