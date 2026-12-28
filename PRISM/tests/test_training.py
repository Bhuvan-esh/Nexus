import tempfile
import unittest
from pathlib import Path

import torch

from prism.tokenizer import load_tokenizer, tokenizer_fingerprint, train_tokenizer
from prism.training import (
    PackedTextDataset,
    save_checkpoint,
    train,
    validation_loss,
)
from prism.config import ModelConfig
from prism.model import PrismForMaskedLM
from prism.evaluation import evaluate_mlm, ranking_metrics
from prism.scoring import PrismScorer


class PrismTrainingTests(unittest.TestCase):
    def _make_tokenizer(self, root: Path) -> tuple[Path, Path]:
        text = root / "tokenizer.txt"
        text.write_text(
            "ಇದು ಕನ್ನಡ ವಾಕ್ಯ.\nಕನ್ನಡ ಭಾಷೆ ಚೆನ್ನಾಗಿದೆ.\n",
            encoding="utf-8",
        )
        model = train_tokenizer(text, root / "prism", vocab_size=300)
        return model, text
    def test_packed_dataset_is_reproducible_and_varies_epochs(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_dir:
            root = Path(temporary_dir)
            data_path = root / "train.txt"
            data_path.write_text(
                "".join(f"ಕನ್ನಡ ವಾಕ್ಯ ಸಂಖ್ಯೆ {index}.\n" for index in range(20)),
                encoding="utf-8",
            )
            tokenizer_path, _ = self._make_tokenizer(root)
            dataset = PackedTextDataset(
                data_path,
                tokenizer_path,
                32,
                1,
                load_tokenizer(tokenizer_path).piece_to_id("[SEP]"),
                seed=13,
            )
            repeat = PackedTextDataset(
                data_path,
                tokenizer_path,
                32,
                1,
                load_tokenizer(tokenizer_path).piece_to_id("[SEP]"),
                seed=13,
            )
            first = [row.tolist() for row in dataset]
            first_repeat = [row.tolist() for row in repeat]
            second = [row.tolist() for row in dataset]
            self.assertEqual(first, first_repeat)
            self.assertNotEqual(first, second)
    def test_ranking_topk_respects_candidate_count(self) -> None:
        metrics = ranking_metrics([1, 6], [5, 6])
        self.assertEqual(metrics["top1_accuracy"], 0.5)
        self.assertEqual(metrics["top5_accuracy"], 0.0)
        self.assertEqual(metrics["top5_evaluable_examples"], 1)

    def test_ranking_topk_is_none_when_not_evaluable(self) -> None:
        metrics = ranking_metrics([1, 2], [2, 3])
        self.assertIsNone(metrics["top5_accuracy"])

    def test_short_cpu_training_smoke_and_checkpoint_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_dir:
            root = Path(temporary_dir)
            data_path = root / "train.txt"
            data_path.write_text(
                "ಇದು ಕನ್ನಡ ವಾಕ್ಯ.\nಇದು ಇನ್ನೊಂದು ವಾಕ್ಯ.\n",
                encoding="utf-8",
            )
            tokenizer_path, _ = self._make_tokenizer(root)
            output_dir = root / "checkpoints"
            checkpoint = train(
                data_path,
                tokenizer_path,
                output_dir,
                preset="S",
                max_steps=2,
                batch_size=2,
                gradient_accumulation_steps=1,
                save_every=1,
                max_sequence_length=32,
                seed=13,
                device="cpu",
            )
            self.assertTrue(checkpoint.is_file())
            saved = torch.load(checkpoint, map_location="cpu", weights_only=True)
            self.assertEqual(saved["step"], 2)
            self.assertIn("tokenizer_sha256", saved)

    def test_checkpoint_contains_tokenizer_fingerprint(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_dir:
            root = Path(temporary_dir)
            tokenizer_path = root / "tokenizer.model"
            tokenizer_path.write_bytes(b"test tokenizer")
            config = ModelConfig(vocab_size=16)
            model = PrismForMaskedLM(config)
            optimizer = torch.optim.AdamW(model.parameters())
            scheduler = torch.optim.lr_scheduler.LambdaLR(
                optimizer, lr_lambda=lambda step: 1.0
            )
            path = root / "checkpoint.pt"
            save_checkpoint(
                path,
                model,
                optimizer,
                scheduler,
                1,
                config,
                tokenizer_path,
                13,
                None,
                0,
                1,
                1,
                512,
                None,
                1,
                5e-4,
                0.05,
                0.01,
                None,
                tokenizer_fingerprint(tokenizer_path),
            )
            checkpoint = torch.load(path, map_location="cpu", weights_only=True)
            self.assertEqual(
                checkpoint["tokenizer_sha256"],
                tokenizer_fingerprint(tokenizer_path),
            )

    def test_resume_training_checkpoint(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_dir:
            root = Path(temporary_dir)
            tokenizer_path, _ = self._make_tokenizer(root)
            data_path = root / "train.txt"
            data_path.write_text("ಇದು ಒಂದು ವಾಕ್ಯ.\nಇದು ಎರಡು ವಾಕ್ಯ.\n", encoding="utf-8")
            first = train(
                data_path,
                tokenizer_path,
                root / "first",
                preset="S",
                max_steps=1,
                batch_size=2,
                gradient_accumulation_steps=1,
                save_every=1,
                max_sequence_length=32,
                seed=13,
                device="cpu",
            )
            resumed = train(
                data_path,
                tokenizer_path,
                root / "first",
                preset="S",
                max_steps=1,
                batch_size=2,
                gradient_accumulation_steps=1,
                save_every=1,
                max_sequence_length=32,
                seed=13,
                device="cpu",
                resume_from=first,
            )
            self.assertTrue(resumed.is_file())

    def test_validation_loss_and_mlm_evaluation(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_dir:
            root = Path(temporary_dir)
            tokenizer_path, _ = self._make_tokenizer(root)
            data_path = root / "train.txt"
            data_path.write_text("ಇದು ಒಂದು ವಾಕ್ಯ.\nಇದು ಎರಡು ವಾಕ್ಯ.\n", encoding="utf-8")
            vocab_size = load_tokenizer(tokenizer_path).get_piece_size()
            config = ModelConfig.preset("S", vocab_size=vocab_size)
            model = PrismForMaskedLM(config)
            checkpoint = root / "checkpoint.pt"
            torch.save(
                {
                    "config": config.to_dict(),
                    "model": model.state_dict(),
                    "tokenizer_sha256": tokenizer_fingerprint(tokenizer_path),
                },
                checkpoint,
            )
            metrics = evaluate_mlm(
                checkpoint,
                tokenizer_path,
                data_path,
                batch_size=2,
                max_sequence_length=32,
                seed=13,
            )
            self.assertGreater(metrics["masked_tokens"], 0)
            special_ids = {
                load_tokenizer(tokenizer_path).unk_id(),
                load_tokenizer(tokenizer_path).piece_to_id("[CLS]"),
                load_tokenizer(tokenizer_path).piece_to_id("[SEP]"),
                load_tokenizer(tokenizer_path).piece_to_id("[MASK]"),
            }
            loss = validation_loss(
                model,
                data_path,
                tokenizer_path,
                32,
                1,
                load_tokenizer(tokenizer_path).piece_to_id("[SEP]"),
                load_tokenizer(tokenizer_path).piece_to_id("[MASK]"),
                special_ids,
                torch.device("cpu"),
            )
            self.assertTrue(loss == loss)

    def test_scoring_single_and_multi_token_candidates(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_dir:
            root = Path(temporary_dir)
            tokenizer_path, _ = self._make_tokenizer(root)
            vocab_size = load_tokenizer(tokenizer_path).get_piece_size()
            config = ModelConfig.preset("S", vocab_size=vocab_size)
            model = PrismForMaskedLM(config)
            checkpoint = root / "checkpoint.pt"
            torch.save(
                {
                    "config": config.to_dict(),
                    "model": model.state_dict(),
                    "tokenizer_sha256": tokenizer_fingerprint(tokenizer_path),
                },
                checkpoint,
            )
            scorer = PrismScorer(checkpoint, tokenizer_path)
            single = scorer.score_candidate("ಇದು", "ವಾಕ್ಯ")
            multi = scorer.score_candidate("ಇದು", "ಕನ್ನಡ ಭಾಷೆ")
            self.assertIsInstance(single, float)
            self.assertIsInstance(multi, float)
            ranked = scorer.score_candidates("ಇದು", ["ವಾಕ್ಯ", "ಕನ್ನಡ", "ವಾಕ್ಯ"])
            self.assertEqual(len(ranked), 2)

    def test_tokenizer_mismatch_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_dir:
            root = Path(temporary_dir)
            tokenizer_path, _ = self._make_tokenizer(root)
            vocab_size = load_tokenizer(tokenizer_path).get_piece_size()
            config = ModelConfig.preset("S", vocab_size=vocab_size)
            checkpoint = root / "checkpoint.pt"
            torch.save(
                {
                    "config": config.to_dict(),
                    "model": PrismForMaskedLM(config).state_dict(),
                    "tokenizer_sha256": "0" * 64,
                },
                checkpoint,
            )
            with self.assertRaises(ValueError):
                PrismScorer(checkpoint, tokenizer_path)


if __name__ == "__main__":
    unittest.main()
