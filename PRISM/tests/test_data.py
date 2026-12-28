import tempfile
import unittest
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from prism.data import (
    filter_text_record,
    iter_parquet_round_robin,
    normalize_text,
    prepare_parquet,
)


class PrismDataTests(unittest.TestCase):
    def test_filter_rejects_corrupt_and_non_kannada_records(self) -> None:
        accepted, normalized = filter_text_record("  ಕನ್ನಡ <b>ವಾಕ್ಯ</b>  ")
        self.assertFalse(accepted)
        self.assertEqual(normalized, "html")

        accepted, normalized = filter_text_record("English only text")
        self.assertFalse(accepted)
        self.assertEqual(normalized, "no-kannada-script")

        accepted, normalized = filter_text_record("ಕನ್ನಡ ವಾಕ್ಯ.")
        self.assertTrue(accepted)
        self.assertEqual(normalized, "ಕನ್ನಡ ವಾಕ್ಯ.")
    def test_normalization_uses_nfc_and_collapses_whitespace(self) -> None:
        self.assertEqual(normalize_text("e\u0301   test\n"), "é test")
        self.assertEqual(normalize_text("ಕನ್ನಡ\u200d"), "ಕನ್ನಡ\u200d")

    def test_filter_rejects_special_token_literals_and_normalizes_bom(self) -> None:
        accepted, normalized = filter_text_record(" \ufeffಕನ್ನಡ ವಾಕ್ಯ")
        self.assertTrue(accepted)
        self.assertEqual(normalized, "ಕನ್ನಡ ವಾಕ್ಯ")
        accepted, reason = filter_text_record("ಕನ್ನಡ [MASK] ವಾಕ್ಯ")
        self.assertFalse(accepted)
        self.assertEqual(reason, "special-token-literal")

    def test_prepare_deduplicates_across_parquet_sources(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_dir:
            root = Path(temporary_dir)
            first = root / "first.parquet"
            second = root / "second.parquet"
            pq.write_table(pa.table({"text": ["ಸಾಮಾನ್ಯ ವಾಕ್ಯ", " ಮೊದಲ  ದಾಖಲೆ "] }), first)
            pq.write_table(pa.table({"sentence": ["ಸಾಮಾನ್ಯ ವಾಕ್ಯ", "ಎರಡನೇ ದಾಖಲೆ"]}), second)

            counts = prepare_parquet([first, second], root / "prepared")

            self.assertEqual(sum(counts.values()), 3)
            prepared = [
                line
                for split in ("train", "validation", "test")
                for line in (root / "prepared" / f"{split}.txt").read_text(
                    encoding="utf-8"
                ).splitlines()
            ]
            self.assertEqual(sorted(prepared), ["ಎರಡನೇ ದಾಖಲೆ", "ಮೊದಲ ದಾಖಲೆ", "ಸಾಮಾನ್ಯ ವಾಕ್ಯ"])

    def test_prepare_preserves_source_round_robin_and_control_filter(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_dir:
            root = Path(temporary_dir)
            first = root / "first.parquet"
            second = root / "second.parquet"
            pq.write_table(pa.table({"text": ["ನಮಸ್ಕಾರ " + str(index) for index in range(20)]}), first)
            pq.write_table(pa.table({"text": ["ಧನ್ಯವಾದ " + str(index) for index in range(20)]}), second)
            counts = prepare_parquet([first, second], root / "prepared", seed=13)
            self.assertEqual(sum(counts.values()), 40)
            accepted, reason = filter_text_record("ಕನ್ನಡ\x0bvಾಕ್ಯ")
            self.assertFalse(accepted)

    def test_round_robin_interleaves_sources_record_by_record(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_dir:
            root = Path(temporary_dir)
            first = root / "first.parquet"
            second = root / "second.parquet"
            pq.write_table(pa.table({"text": ["A1", "A2", "A3"]}), first)
            pq.write_table(pa.table({"text": ["B1", "B2"]}), second)
            records = [value for _source, value in iter_parquet_round_robin([first, second])]
            self.assertEqual(records, ["A1", "B1", "A2", "B2", "A3"])


if __name__ == "__main__":
    unittest.main()
