"""
Construit la base de données JSON à partir du tableau brut extrait du PDF
(Fiche-technique-API-20E.pdf, Tableau d'Identification API 20E V4.1).

Cette version corrige l'extraction précédente : le texte source
(data/raw_table_full.txt) a été obtenu avec `pdftotext -layout`, qui
préserve l'alignement des colonnes du PDF (contrairement à l'extraction de
texte "à plat" utilisée initialement, qui avait fait perdre la colonne ARA
et plusieurs colonnes de tests complémentaires).

Le tableau du PDF comporte, dans l'ordre, les 27 colonnes suivantes :
ONPG ADH LDC ODC CIT H2S URE TDA IND VP GEL GLU MAN INO SOR RHA SAC MEL AMY
ARA OX NO2 N2 MOB McC OF/O OF/F

Règle stricte : aucune valeur n'est devinée. Si une ligne n'a pas exactement
27 valeurs numériques terminales, elle est REJETEE et journalisée dans le
rapport de contrôle qualité (extraction_report.json) plutôt que d'être
insérée avec une valeur supposée.
"""
import json
import os

# Les 20 tests utilisés pour le calcul du profil numérique à 7 chiffres
# (méthode décrite dans la notice : groupes de 3, valeurs 1/2/4, dernier
# groupe à 2 tests seulement AMY=1 / ARA=2).
PROFILE_TESTS = [
    "ONPG", "ADH", "LDC", "ODC", "CIT", "H2S", "URE", "TDA", "IND",
    "VP", "GEL", "GLU", "MAN", "INO", "SOR", "RHA", "SAC", "MEL", "AMY", "ARA",
]

# Colonnes supplémentaires présentes dans le même tableau du PDF (pourcentages
# documentés), mais qui NE FONT PAS PARTIE du profil à 7 chiffres :
# - OX : 21e test, indépendant (cf. notice, paragraphe "Mode opératoire / Test oxydase")
# - NO2, N2, MOB, McC, OF/O, OF/F : tests complémentaires (cf. notice,
#   paragraphe "Interprétation", tests utilisés pour un profil étendu à 9 chiffres
#   ou pour lever une indétermination)
SUPPLEMENTARY_COLUMNS = ["OX", "NO2", "N2", "MOB", "McC", "OF_O", "OF_F"]

ALL_COLUMNS = PROFILE_TESTS + SUPPLEMENTARY_COLUMNS  # 27 colonnes au total

HERE = os.path.dirname(os.path.abspath(__file__))
RAW_PATH = os.path.join(HERE, "raw_table_full.txt")
OUT_PATH = os.path.join(HERE, "api20e_database.json")
REPORT_PATH = os.path.join(HERE, "extraction_report.json")

SOURCE_DOCUMENT = "Fiche-technique-API-20E.pdf"
SOURCE_LABEL = "API 20E V4.1 - Tableau d'Identification"
SOURCE_PAGES = (
    "bioMérieux SA, réf. 07584J - xl - 2010/05, Tableau d'Identification, "
    "pages I-II-III de la notice (numérotation romaine en pied de page)"
)


def _is_value_token(tok):
    return tok.replace(".", "", 1).isdigit() and 0 <= int(float(tok)) <= 100


def parse_line(line, n_columns=len(ALL_COLUMNS)):
    """
    Prend TOUJOURS les N derniers tokens de la ligne comme valeurs, quel que
    soit ce qui précède (certains noms d'espèce se terminent eux-mêmes par un
    chiffre, ex. "Escherichia coli 1", "Pantoea spp 1" ; d'autres, comme
    "Salmonella spp", n'ont pas de numéro et leur première valeur (ONPG) est
    elle-même un petit nombre comme "1" — d'où l'importance de compter
    strictement depuis la fin plutôt que de deviner une frontière).
    Retourne (nom_espece, liste_valeurs) ou None si la ligne ne correspond
    pas exactement au format attendu (27 valeurs numériques terminales).
    """
    tokens = line.strip().split()
    if len(tokens) <= n_columns:
        return None
    name_tokens = tokens[:-n_columns]
    value_tokens = tokens[-n_columns:]
    if not all(_is_value_token(t) for t in value_tokens):
        return None
    values = [int(float(t)) for t in value_tokens]
    species_name = " ".join(name_tokens)
    return species_name, values


def build():
    with open(RAW_PATH, encoding="utf-8") as f:
        lines = [l for l in f.read().splitlines() if l.strip()]

    database = []
    report = {
        "source_document": SOURCE_DOCUMENT,
        "source_label": SOURCE_LABEL,
        "source_pages": SOURCE_PAGES,
        "expected_columns": ALL_COLUMNS,
        "total_lines_processed": len(lines),
        "accepted": 0,
        "rejected": 0,
        "rejected_lines": [],
        "duplicate_species_names": [],
    }

    seen_names = {}

    for line in lines:
        parsed = parse_line(line)
        if parsed is None:
            report["rejected"] += 1
            report["rejected_lines"].append(
                {"line": line, "reason": "nombre de valeurs numériques terminales != 27, ligne exclue (non devinée)"}
            )
            continue
        species_name, values = parsed

        entry = {
            "species": species_name,
            "source": SOURCE_LABEL,
            "source_document": SOURCE_DOCUMENT,
            "source_pages": SOURCE_PAGES,
        }
        for col, val in zip(ALL_COLUMNS, values):
            entry[col] = val
        database.append(entry)
        report["accepted"] += 1

        seen_names.setdefault(species_name, 0)
        seen_names[species_name] += 1

    for name, count in seen_names.items():
        if count > 1:
            report["duplicate_species_names"].append({"species": name, "occurrences": count})

    report["total_species"] = len(database)
    report["total_reactions_extracted"] = sum(
        1 for e in database for c in ALL_COLUMNS if e.get(c) is not None
    )
    report["total_reactions_expected"] = len(database) * len(ALL_COLUMNS)
    report["unknown_reactions"] = report["total_reactions_expected"] - report["total_reactions_extracted"]

    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(database, f, ensure_ascii=False, indent=2)

    with open(REPORT_PATH, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    print("=== Rapport d'extraction ===")
    print(f"Nombre total d'espèces/profils     : {report['total_species']}")
    print(f"Lignes rejetées                    : {report['rejected']}")
    print(f"Réactions correctement extraites   : {report['total_reactions_extracted']} / {report['total_reactions_expected']}")
    print(f"Réactions inconnues (null)         : {report['unknown_reactions']}")
    print(f"Noms d'espèces en double            : {len(report['duplicate_species_names'])}")
    if report["rejected_lines"]:
        print("\nLignes exclues (voir extraction_report.json) :")
        for r in report["rejected_lines"]:
            print(f"  - {r['line'][:70]}")
    if report["duplicate_species_names"]:
        print("\nATTENTION - noms en double (à vérifier, NE PAS fusionner) :")
        for d in report["duplicate_species_names"]:
            print(f"  - {d['species']} ({d['occurrences']}x)")


if __name__ == "__main__":
    build()
