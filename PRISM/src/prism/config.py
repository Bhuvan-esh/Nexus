from dataclasses import asdict, dataclass
from typing import Literal


@dataclass(frozen=True)
class ModelConfig:
    vocab_size: int = 16_000
    hidden_size: int = 256
    num_hidden_layers: int = 4
    num_attention_heads: int = 4
    intermediate_size: int = 1_024
    max_position_embeddings: int = 512
    dropout: float = 0.1
    layer_norm_eps: float = 1e-5
    initializer_range: float = 0.02
    pad_token_id: int = 1

    def __post_init__(self) -> None:
        if self.vocab_size <= 0 or self.hidden_size <= 0:
            raise ValueError("vocab_size and hidden_size must be positive")
        if self.num_hidden_layers <= 0 or self.num_attention_heads <= 0:
            raise ValueError("The encoder needs at least one layer and attention head")
        if self.hidden_size % self.num_attention_heads:
            raise ValueError("hidden_size must be divisible by num_attention_heads")
        if self.intermediate_size <= 0 or self.max_position_embeddings <= 0:
            raise ValueError("intermediate_size and max_position_embeddings must be positive")
        if not 0.0 <= self.dropout < 1.0:
            raise ValueError("dropout must be in [0, 1)")
        if not 0 <= self.pad_token_id < self.vocab_size:
            raise ValueError("pad_token_id must be inside the vocabulary")

    @classmethod
    def preset(cls, name: Literal["S", "M"], vocab_size: int = 16_000) -> "ModelConfig":
        if name == "S":
            return cls(vocab_size=vocab_size)
        if name == "M":
            return cls(
                vocab_size=vocab_size,
                hidden_size=384,
                num_hidden_layers=6,
                num_attention_heads=6,
                intermediate_size=1_536,
            )
        raise ValueError(f"Unknown PRISM preset: {name}")

    def to_dict(self) -> dict[str, int | float]:
        return asdict(self)

