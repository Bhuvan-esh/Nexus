from __future__ import annotations

import argparse
import json
from pathlib import Path

import torch

from prism.config import ModelConfig
from prism.data import audit_parquet, prepare_parquet
from prism.model import PrismForMaskedLM
from prism.scoring import PrismScorer
from prism.tokenizer import load_tokenizer, train_tokenizer
from prism.training import train
from prism.evaluation import evaluate_candidate_ranking, evaluate_mlm


def _paths(values: list[str]) -> list[Path]:
    paths = [Path(value) for value in values]
    missing = [str(path) for path in paths if not path.is_file()]
    if missing:
        raise FileNotFoundError(f"Input files not found: {', '.join(missing)}")
    return paths


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="prism", description="Train the PRISM Kannada MLM")
    commands = parser.add_subparsers(dest="command", required=True)

    audit = commands.add_parser("audit", help="Count rows, words and characters in parquet files")
    audit.add_argument("parquet", nargs="+")
    audit.add_argument("--text-column")
    audit.add_argument("--output", type=Path)

    prepare = commands.add_parser("prepare", help="Normalize, deduplicate and split parquet text")
    prepare.add_argument("parquet", nargs="+")
    prepare.add_argument("--output-dir", type=Path, default=Path("data/processed"))
    prepare.add_argument("--text-column")
    prepare.add_argument("--train-percent", type=int, default=90)
    prepare.add_argument("--validation-percent", type=int, default=5)
    prepare.add_argument("--seed", type=int, default=13)

    tokenizer = commands.add_parser("train-tokenizer", help="Train the Unigram tokenizer")
    tokenizer.add_argument("--input", type=Path, required=True)
    tokenizer.add_argument("--model-prefix", type=Path, default=Path("artifacts/tokenizer/prism"))
    tokenizer.add_argument("--vocab-size", type=int, default=16_000)

    count_tokens = commands.add_parser(
        "count-tokens", help="Count encoded tokens in cleaned text files"
    )
    count_tokens.add_argument("text", nargs="+")
    count_tokens.add_argument("--tokenizer", type=Path, required=True)

    model = commands.add_parser("model-info", help="Show model size and verify a preset")
    model.add_argument("--preset", choices=("S", "M"), default="S")
    model.add_argument("--vocab-size", type=int, default=16_000)

    encode = commands.add_parser("encode", help="Create a pooled contextual embedding")
    encode.add_argument("--checkpoint", type=Path, required=True)
    encode.add_argument("--tokenizer", type=Path, required=True)
    encode.add_argument("--text", required=True)

    score = commands.add_parser("score", help="Score a Kannada sentence or candidate")
    score.add_argument("--checkpoint", type=Path, required=True)
    score.add_argument("--tokenizer", type=Path, required=True)
    score.add_argument("--text", required=True)
    score.add_argument("--context")
    evaluation = commands.add_parser("evaluate", help="Evaluate masked-token MLM metrics")
    evaluation.add_argument("--checkpoint", type=Path, required=True)
    evaluation.add_argument("--tokenizer", type=Path, required=True)
    evaluation.add_argument("--data", type=Path, required=True)
    evaluation.add_argument("--batch-size", type=int, default=32)
    evaluation.add_argument("--max-sequence-length", type=int, default=512)
    evaluation.add_argument("--seed", type=int, default=13)
    ranking = commands.add_parser("evaluate-ranking", help="Evaluate labelled Kannada candidate ranking")
    ranking.add_argument("--examples", type=Path, required=True)
    ranking.add_argument("--checkpoint", type=Path, required=True)
    ranking.add_argument("--tokenizer", type=Path, required=True)

    training = commands.add_parser("train", help="Pretrain PRISM using masked language modeling")
    training.add_argument("--data", type=Path, required=True)
    training.add_argument("--tokenizer", type=Path, required=True)
    training.add_argument("--output-dir", type=Path, default=Path("artifacts/checkpoints"))
    training.add_argument("--preset", choices=("S", "M"), default="S")
    training.add_argument("--max-steps", type=int, default=10_000)
    training.add_argument("--batch-size", type=int, default=16)
    training.add_argument("--gradient-accumulation-steps", type=int, default=4)
    training.add_argument("--learning-rate", type=float, default=5e-4)
    training.add_argument("--weight-decay", type=float, default=0.01)
    training.add_argument("--warmup-ratio", type=float, default=0.05)
    training.add_argument("--save-every", type=int, default=500)
    training.add_argument("--max-sequence-length", type=int, default=512)
    training.add_argument("--seed", type=int, default=13)
    training.add_argument("--device", default="auto")
    training.add_argument("--resume-from", type=Path)
    training.add_argument("--validation-data", type=Path)
    training.add_argument("--validation-every", type=int, default=0)
    return parser


def main() -> None:
    args = build_parser().parse_args()
    if args.command == "audit":
        report = audit_parquet(_paths(args.parquet), args.text_column)
        serialized = json.dumps(report, ensure_ascii=False, indent=2)
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(serialized + "\n", encoding="utf-8")
        print(serialized)
    elif args.command == "prepare":
        counts = prepare_parquet(
            _paths(args.parquet),
            args.output_dir,
            args.text_column,
            args.train_percent,
            args.validation_percent,
            args.seed,
        )
        print(json.dumps(counts, ensure_ascii=False, indent=2))
    elif args.command == "train-tokenizer":
        if not args.input.is_file():
            raise FileNotFoundError(f"Training text not found: {args.input}")
        print(train_tokenizer(args.input, args.model_prefix, args.vocab_size))
    elif args.command == "count-tokens":
        processor = load_tokenizer(args.tokenizer)
        counts = {}
        for value in args.text:
            path = Path(value)
            if not path.is_file():
                raise FileNotFoundError(f"Text file not found: {path}")
            with path.open(encoding="utf-8") as text_file:
                counts[str(path)] = sum(
                    len(processor.encode(line.strip(), out_type=int)) for line in text_file
                )
        print(json.dumps({"files": counts, "total_tokens": sum(counts.values())}, indent=2))
    elif args.command == "model-info":
        config = ModelConfig.preset(args.preset, vocab_size=args.vocab_size)
        model = PrismForMaskedLM(config)
        print(
            json.dumps(
                {
                    "preset": args.preset,
                    "config": config.to_dict(),
                    "parameters": model.parameter_count(),
                },
                indent=2,
            )
        )
    elif args.command == "encode":
        tokenizer = load_tokenizer(args.tokenizer)
        model = PrismForMaskedLM.from_checkpoint(args.checkpoint).eval()
        token_ids = tokenizer.encode(args.text, out_type=int)
        if not token_ids:
            raise ValueError("Text must contain at least one tokenizer token")
        input_ids = torch.tensor([token_ids], dtype=torch.long)
        with torch.no_grad():
            hidden_states = model.encode(input_ids)
            embedding = hidden_states.mean(dim=1)[0].tolist()
        print(json.dumps({"embedding": embedding}, ensure_ascii=False))
    elif args.command == "score":
        scorer = PrismScorer(args.checkpoint, args.tokenizer)
        score = (
            scorer.score_candidate(args.context, args.text)
            if args.context is not None
            else scorer.score_sentence(args.text)
        )
        print(json.dumps({"score": score}, ensure_ascii=False))
    elif args.command == "evaluate":
        metrics = evaluate_mlm(
            args.checkpoint,
            args.tokenizer,
            args.data,
            args.batch_size,
            args.max_sequence_length,
            args.seed,
        )
        print(json.dumps(metrics, ensure_ascii=False, indent=2))
    elif args.command == "evaluate-ranking":
        metrics = evaluate_candidate_ranking(
            args.examples,
            args.checkpoint,
            args.tokenizer,
        )
        print(json.dumps(metrics, ensure_ascii=False, indent=2))
    elif args.command == "train":
        if not args.data.is_file():
            raise FileNotFoundError(f"Training text not found: {args.data}")
        if not args.tokenizer.is_file():
            raise FileNotFoundError(f"Tokenizer model not found: {args.tokenizer}")
        checkpoint = train(
            args.data,
            args.tokenizer,
            args.output_dir,
            args.preset,
            args.max_steps,
            args.batch_size,
            args.gradient_accumulation_steps,
            args.learning_rate,
            args.weight_decay,
            args.warmup_ratio,
            args.save_every,
            args.max_sequence_length,
            args.seed,
            args.device,
            args.resume_from,
            args.validation_data,
            args.validation_every,
        )
        print(f"Training complete: {checkpoint}")


if __name__ == "__main__":
    main()

