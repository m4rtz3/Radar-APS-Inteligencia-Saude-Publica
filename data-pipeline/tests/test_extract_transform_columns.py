from __future__ import annotations

import importlib.util
import json
import sys
import unittest
from pathlib import Path


SCRIPT_PATH = (
    Path(__file__).resolve().parents[1]
    / "scripts"
    / "01_extract_transform_datasus.py"
)
SPEC = importlib.util.spec_from_file_location("extract_transform_datasus", SCRIPT_PATH)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError(f"Não foi possível carregar {SCRIPT_PATH}.")
EXTRACT_TRANSFORM = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = EXTRACT_TRANSFORM
SPEC.loader.exec_module(EXTRACT_TRANSFORM)


class CnesColumnTests(unittest.TestCase):
    def test_recognizes_cnes_type_column_alias(self) -> None:
        result = EXTRACT_TRANSFORM._column_name(
            ["CNES", "CODUFMUN", "TP_UNID"],
            ("TP_UNIDADE", "CO_TIPO_UNIDADE", "TP_UNID"),
            "tipo do estabelecimento do CNES-ST",
        )

        self.assertEqual(result, "TP_UNID")

    def test_accepts_competence_snapshot_without_status_column(self) -> None:
        with self.assertWarnsRegex(RuntimeWarning, "não contém coluna de situação"):
            result = EXTRACT_TRANSFORM._active_filter(
                ["CNES", "CODUFMUN", "TP_UNID", "COMPETEN", "DT_ATUAL"]
            )

        self.assertEqual(result, "TRUE")

    def test_rejects_unknown_layout_without_status_column(self) -> None:
        with self.assertRaisesRegex(ValueError, "layout de competência"):
            EXTRACT_TRANSFORM._active_filter(["CNES", "CODUFMUN", "TP_UNID"])


class IcsapAggregationTests(unittest.TestCase):
    def test_includes_all_groups_and_counts_each_admission_once_per_group(self) -> None:
        import duckdb

        with duckdb.connect() as connection:
            connection.execute(
                "CREATE TABLE municipalities_input (codigo_ibge VARCHAR)"
            )
            connection.executemany(
                "INSERT INTO municipalities_input VALUES (?)",
                [("000001",), ("000002",)],
            )
            connection.register("icsap_prefixes", EXTRACT_TRANSFORM._cid_prefix_rows())
            connection.execute(
                """
                CREATE TABLE sih_deduplicated (
                    codigo_ibge VARCHAR,
                    cid VARCHAR,
                    source_row BIGINT
                )
                """
            )
            connection.executemany(
                "INSERT INTO sih_deduplicated VALUES (?, ?, ?)",
                [
                    ("000001", "A170", 1),
                    ("000001", "I10", 2),
                    ("000001", "I11", 3),
                    ("000001", "E11", 4),
                    ("000001", "J45", 5),
                ],
            )

            EXTRACT_TRANSFORM._register_icsap_group_views(connection)
            totals = dict(
                connection.execute(
                    "SELECT codigo_ibge, internacoes_icsap_por_grupo "
                    "FROM icsap_group_totals"
                ).fetchall()
            )

        expected_groups = set(EXTRACT_TRANSFORM.CIDS_ICSAP)
        first_municipality = json.loads(totals["000001"])
        second_municipality = json.loads(totals["000002"])

        self.assertEqual(set(first_municipality), expected_groups)
        self.assertEqual(len(first_municipality), 19)
        self.assertEqual(first_municipality["prevencao_imunizacao"], 1)
        self.assertEqual(first_municipality["hipertensao"], 2)
        self.assertEqual(first_municipality["diabetes"], 1)
        self.assertEqual(first_municipality["asma"], 1)
        self.assertTrue(all(value == 0 for value in second_municipality.values()))


if __name__ == "__main__":
    unittest.main()
