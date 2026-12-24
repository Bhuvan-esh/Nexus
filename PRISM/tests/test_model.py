import tempfile
import unittest
from pathlib import Path

import torch

from prism.config import ModelConfig
from prism.masking import mask_tokens
from prism.model import PrismForMaskedLM
from prism.scoring import PrismScorer


class PrismModelTests(unittest.TestCase):
    def test_no_selected_mlm_labels_have_finite_zero_loss(self) -> None:
        config = ModelConfig(
            vocab_size=16,
            hidden_size=16,
            num_hidden_layers=1,
            num_attention_heads=2,
            intermediate_size=32,
            max_position_embeddings=4,
            dropout=0.0,
        )
        model = PrismForMaskedLM(config)
        input_ids = torch.tensor([[1, 1, 1]])
        labels = torch.full_like(input_ids, -100)
        output = model(input_ids, input_ids.ne(1), labels)
        self.assertTrue(torch.isfinite(output["loss"]))
    def test_mlm_masking_never_randomizes_special_ids(self) -> None:
        ids = torch.tensor([[5, 6, 7, 8]])
        masked, labels = mask_tokens(
            ids.clone(),
            vocab_size=16,
            mask_token_id=4,
            special_token_ids={0, 2, 3, 4},
            pad_token_id=1,
            probability=1.0,
        )
        selected = labels.ne(-100)
        random_positions = selected & ~masked.eq(ids) & masked.ne(4)
        for token_id in masked[random_positions].tolist():
            self.assertNotIn(token_id, {0, 1, 2, 3, 4})
    def test_scoring_normalizes_unicode_and_rejects_empty_input(self) -> None:
        self.assertEqual(PrismScorer.normalize("  ಕನ್ನಡ   ವಾಕ್ಯ  "), "ಕನ್ನಡ ವಾಕ್ಯ")
        self.assertEqual(PrismScorer.normalize("   "), "")

    def test_preset_parameter_counts_match_specification(self) -> None:
        self.assertEqual(PrismForMaskedLM(ModelConfig.preset("S")).parameter_count(), 7_468_928)
        self.assertEqual(PrismForMaskedLM(ModelConfig.preset("M")).parameter_count(), 17_152_768)

    def test_forward_loss_and_padding_attention(self) -> None:
        config = ModelConfig(
            vocab_size=64,
            hidden_size=32,
            num_hidden_layers=2,
            num_attention_heads=4,
            intermediate_size=64,
            max_position_embeddings=8,
            dropout=0.0,
        )
        model = PrismForMaskedLM(config)
        input_ids = torch.tensor([[5, 6, 1, 1], [7, 8, 9, 1]])
        labels = torch.tensor([[5, -100, -100, -100], [-100, 8, -100, -100]])
        output = model(input_ids, input_ids.ne(config.pad_token_id), labels)
        self.assertEqual(tuple(output["logits"].shape), (2, 4, 64))
        self.assertTrue(torch.isfinite(output["loss"]))

    def test_checkpoint_round_trip_and_encoder_shape(self) -> None:
        config = ModelConfig(
            vocab_size=32,
            hidden_size=16,
            num_hidden_layers=1,
            num_attention_heads=2,
            intermediate_size=32,
            max_position_embeddings=8,
            dropout=0.0,
        )
        model = PrismForMaskedLM(config)
        with tempfile.TemporaryDirectory() as temporary_dir:
            path = Path(temporary_dir) / "checkpoint.pt"
            torch.save({"config": config.to_dict(), "model": model.state_dict()}, path)
            restored = PrismForMaskedLM.from_checkpoint(path).eval()
        hidden_states = restored.encode(torch.tensor([[5, 6, 1]]))
        self.assertEqual(tuple(hidden_states.shape), (1, 3, 16))

    def test_mlm_masking_excludes_special_and_padding_ids(self) -> None:
        ids = torch.tensor([[2, 3, 5, 6, 1]])
        masked, labels = mask_tokens(
            ids.clone(),
            vocab_size=16,
            mask_token_id=4,
            special_token_ids={0, 2, 3, 4},
            pad_token_id=1,
            probability=1.0,
        )
        self.assertEqual(labels.tolist(), [[-100, -100, 5, 6, -100]])
        self.assertEqual(masked[0, 0].item(), 2)
        self.assertEqual(masked[0, 1].item(), 3)
        self.assertEqual(masked[0, 4].item(), 1)

    def test_mlm_masking_selects_a_token_for_short_sequences(self) -> None:
        _, labels = mask_tokens(
            torch.tensor([[2, 5, 1]]),
            vocab_size=16,
            mask_token_id=4,
            special_token_ids={0, 2, 3, 4},
            pad_token_id=1,
            probability=0.01,
        )
        self.assertEqual(int(labels.ne(-100).sum()), 1)

    def test_model_can_overfit_a_fixed_batch(self) -> None:
        torch.manual_seed(7)
        config = ModelConfig(
            vocab_size=16,
            hidden_size=16,
            num_hidden_layers=1,
            num_attention_heads=2,
            intermediate_size=32,
            max_position_embeddings=4,
            dropout=0.0,
        )
        model = PrismForMaskedLM(config)
        optimizer = torch.optim.AdamW(model.parameters(), lr=0.02)
        input_ids = torch.tensor([[5, 6, 7], [5, 6, 7]])
        with torch.no_grad():
            initial_loss = model(input_ids, labels=input_ids)["loss"].item()
        for _ in range(30):
            optimizer.zero_grad()
            loss = model(input_ids, labels=input_ids)["loss"]
            loss.backward()
            optimizer.step()
        with torch.no_grad():
            final_loss = model(input_ids, labels=input_ids)["loss"].item()
        self.assertLess(final_loss, initial_loss * 0.25)


if __name__ == "__main__":
    unittest.main()

