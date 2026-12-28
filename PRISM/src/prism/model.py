from __future__ import annotations

from pathlib import Path

import torch
from torch import Tensor, nn
from torch.nn import functional as F

from prism.config import ModelConfig


class SelfAttention(nn.Module):
    def __init__(self, config: ModelConfig) -> None:
        super().__init__()
        self.num_heads = config.num_attention_heads
        self.head_size = config.hidden_size // config.num_attention_heads
        self.query = nn.Linear(config.hidden_size, config.hidden_size)
        self.key = nn.Linear(config.hidden_size, config.hidden_size)
        self.value = nn.Linear(config.hidden_size, config.hidden_size)
        self.output = nn.Linear(config.hidden_size, config.hidden_size)
        self.dropout = nn.Dropout(config.dropout)

    def forward(self, hidden_states: Tensor, padding_mask: Tensor | None) -> Tensor:
        batch, sequence, width = hidden_states.shape

        def split_heads(layer: nn.Linear) -> Tensor:
            return layer(hidden_states).view(
                batch, sequence, self.num_heads, self.head_size
            ).transpose(1, 2)

        query = split_heads(self.query)
        key = split_heads(self.key)
        value = split_heads(self.value)
        attention_mask = None
        if padding_mask is not None:
            attention_mask = padding_mask[:, None, None, :].to(dtype=torch.bool)
        attended = F.scaled_dot_product_attention(
            query,
            key,
            value,
            attn_mask=None if attention_mask is None else ~attention_mask,
            dropout_p=self.dropout.p if self.training else 0.0,
        )
        attended = attended.transpose(1, 2).contiguous().view(batch, sequence, width)
        return self.output(attended)


class EncoderBlock(nn.Module):
    def __init__(self, config: ModelConfig) -> None:
        super().__init__()
        self.attention_norm = nn.LayerNorm(config.hidden_size, eps=config.layer_norm_eps)
        self.attention = SelfAttention(config)
        self.attention_dropout = nn.Dropout(config.dropout)
        self.feed_forward_norm = nn.LayerNorm(config.hidden_size, eps=config.layer_norm_eps)
        self.feed_forward = nn.Sequential(
            nn.Linear(config.hidden_size, config.intermediate_size),
            nn.GELU(),
            nn.Linear(config.intermediate_size, config.hidden_size),
        )
        self.feed_forward_dropout = nn.Dropout(config.dropout)

    def forward(self, hidden_states: Tensor, padding_mask: Tensor | None) -> Tensor:
        hidden_states = hidden_states + self.attention_dropout(
            self.attention(self.attention_norm(hidden_states), padding_mask)
        )
        return hidden_states + self.feed_forward_dropout(
            self.feed_forward(self.feed_forward_norm(hidden_states))
        )


class PrismForMaskedLM(nn.Module):
    def __init__(self, config: ModelConfig) -> None:
        super().__init__()
        self.config = config
        self.token_embeddings = nn.Embedding(config.vocab_size, config.hidden_size)
        self.position_embeddings = nn.Embedding(
            config.max_position_embeddings, config.hidden_size
        )
        self.embedding_dropout = nn.Dropout(config.dropout)
        self.layers = nn.ModuleList(
            EncoderBlock(config) for _ in range(config.num_hidden_layers)
        )
        self.final_norm = nn.LayerNorm(config.hidden_size, eps=config.layer_norm_eps)
        self.mlm_dense = nn.Linear(config.hidden_size, config.hidden_size)
        self.mlm_norm = nn.LayerNorm(config.hidden_size, eps=config.layer_norm_eps)
        self.output_bias = nn.Parameter(torch.zeros(config.vocab_size))
        self.apply(self._initialize)

    @classmethod
    def from_checkpoint(
        cls, checkpoint_path: str | Path, map_location: str | torch.device = "cpu"
    ) -> "PrismForMaskedLM":
        checkpoint = torch.load(checkpoint_path, map_location=map_location, weights_only=True)
        known_fields = set(ModelConfig.__dataclass_fields__)
        config_values = {
            key: value
            for key, value in checkpoint["config"].items()
            if key in known_fields
        }
        model = cls(ModelConfig(**config_values)).to(map_location)
        state_dict = checkpoint["model"]
        if any(key.startswith("_orig_mod.") or key.startswith("module.") for key in state_dict):
            state_dict = {
                key.removeprefix("_orig_mod.").removeprefix("module."): value
                for key, value in state_dict.items()
            }
        model.load_state_dict(state_dict)
        model.eval()
        return model

    def _initialize(self, module: nn.Module) -> None:
        if isinstance(module, (nn.Linear, nn.Embedding)):
            nn.init.normal_(module.weight, mean=0.0, std=self.config.initializer_range)
            if isinstance(module, nn.Linear) and module.bias is not None:
                nn.init.zeros_(module.bias)
        elif isinstance(module, nn.LayerNorm):
            nn.init.ones_(module.weight)
            nn.init.zeros_(module.bias)

    def forward(
        self,
        input_ids: Tensor,
        attention_mask: Tensor | None = None,
        labels: Tensor | None = None,
    ) -> dict[str, Tensor]:
        hidden_states = self.encode(input_ids, attention_mask)
        hidden_states = self.mlm_norm(F.gelu(self.mlm_dense(hidden_states)))
        logits = F.linear(hidden_states, self.token_embeddings.weight, self.output_bias)

        output = {"logits": logits}
        if labels is not None:
            if labels.shape != input_ids.shape:
                raise ValueError("labels must match input_ids shape")
            logits_flat = logits.reshape(-1, self.config.vocab_size)
            labels_flat = labels.reshape(-1)
            selected = labels_flat.ne(-100)
            if not torch.any(selected):
                output["loss"] = logits_flat.sum() * 0.0
            else:
                output["loss"] = F.cross_entropy(
                    logits_flat[selected],
                    labels_flat[selected],
                    reduction="mean",
                )
        return output

    def encode(self, input_ids: Tensor, attention_mask: Tensor | None = None) -> Tensor:
        if input_ids.ndim != 2:
            raise ValueError("input_ids must have shape [batch, sequence]")
        batch, sequence = input_ids.shape
        if sequence == 0:
            raise ValueError("input_ids must contain at least one token")
        if sequence > self.config.max_position_embeddings:
            raise ValueError(
                f"Sequence length {sequence} exceeds maximum "
                f"{self.config.max_position_embeddings}"
            )
        if attention_mask is None:
            attention_mask = input_ids.ne(self.config.pad_token_id)
        if attention_mask.shape != input_ids.shape:
            raise ValueError("attention_mask must match input_ids shape")
        attention_mask = attention_mask.to(dtype=torch.bool).clone()
        attention_mask = attention_mask.to(dtype=torch.bool)
        for row in range(batch):
            if not bool(attention_mask[row].any()):
                attention_mask[row, 0] = True

        positions = torch.arange(sequence, device=input_ids.device).expand(batch, sequence)
        hidden_states = self.embedding_dropout(
            self.token_embeddings(input_ids) + self.position_embeddings(positions)
        )
        padding_mask = ~attention_mask.to(dtype=torch.bool)
        for layer in self.layers:
            hidden_states = layer(hidden_states, padding_mask)
        return self.final_norm(hidden_states)

    def parameter_count(self) -> int:
        return sum(parameter.numel() for parameter in self.parameters())

