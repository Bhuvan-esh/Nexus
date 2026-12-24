import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from prism.tokenizer import load_tokenizer, tokenizer_fingerprint


class PrismTokenizerTests(unittest.TestCase):
    def test_tokenizer_fingerprint_is_sha256(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_dir:
            path = Path(temporary_dir) / "tokenizer.model"
            path.write_bytes(b"known tokenizer bytes")
            self.assertEqual(
                tokenizer_fingerprint(path),
                "a7941e1f3d26e7c1e2d0092d84dd4eb46b8fd98ba71ef1447abb96069f6c207d",
            )
    def test_load_tokenizer_accepts_string_path(self) -> None:
        pieces = {"[PAD]": 1, "[UNK]": 0, "[CLS]": 2, "[SEP]": 3, "[MASK]": 4}
        with tempfile.TemporaryDirectory() as temporary_dir:
            model_path = Path(temporary_dir) / "tokenizer.model"
            model_path.touch()
            with patch("prism.tokenizer.sentencepiece.SentencePieceProcessor") as factory:
                processor = factory.return_value
                processor.piece_to_id.side_effect = pieces.__getitem__
                processor.id_to_piece.side_effect = {
                    token_id: token for token, token_id in pieces.items()
                }.__getitem__

                loaded = load_tokenizer(str(model_path))

                self.assertIs(loaded, processor)
                factory.assert_called_once_with(model_file=str(model_path))


if __name__ == "__main__":
    unittest.main()
