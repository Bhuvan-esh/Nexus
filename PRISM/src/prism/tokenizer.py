from pathlib import Path
import hashlib

import sentencepiece as sentencepiece


SPECIAL_TOKENS = ("[CLS]", "[SEP]", "[MASK]")


def train_tokenizer(
    input_path: Path,
    model_prefix: Path,
    vocab_size: int = 16_000,
) -> Path:
    if vocab_size < 300:
        raise ValueError("vocab_size must be at least 300 when byte fallback is enabled")
    model_prefix.parent.mkdir(parents=True, exist_ok=True)
    sentencepiece.SentencePieceTrainer.train(
        input=str(input_path),
        model_prefix=str(model_prefix),
        model_type="unigram",
        vocab_size=vocab_size,
        character_coverage=0.9995,
        byte_fallback=True,
        unk_piece="[UNK]",
        unk_id=0,
        pad_piece="[PAD]",
        pad_id=1,
        bos_id=-1,
        eos_id=-1,
        user_defined_symbols=list(SPECIAL_TOKENS),
        shuffle_input_sentence=False,
        input_sentence_size=0,
        normalization_rule_name="nmt_nfkc",
        max_sentence_length=1_000_000,
        train_extremely_large_corpus=True,
        hard_vocab_limit=False,
    )
    return model_prefix.with_suffix(".model")


def load_tokenizer(model_path: str | Path) -> sentencepiece.SentencePieceProcessor:
    model_path = Path(model_path)
    if not model_path.is_file():
        raise FileNotFoundError(f"SentencePiece model not found: {model_path}")
    processor = sentencepiece.SentencePieceProcessor(model_file=str(model_path))
    for token in ("[PAD]", "[UNK]", *SPECIAL_TOKENS):
        token_id = processor.piece_to_id(token)
        if processor.id_to_piece(token_id) != token:
            raise ValueError(f"Tokenizer is missing required special token {token}")
    return processor


def tokenizer_fingerprint(model_path: str | Path) -> str:
    path = Path(model_path)
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

