from __future__ import annotations

import torch
from torch import Tensor


def mask_tokens(
    input_ids: Tensor,
    vocab_size: int,
    mask_token_id: int,
    special_token_ids: set[int],
    pad_token_id: int,
    probability: float = 0.15,
) -> tuple[Tensor, Tensor]:
    if not 0.0 < probability <= 1.0:
        raise ValueError("probability must be in (0, 1]")
    labels = input_ids.clone()
    eligible = torch.ones_like(input_ids, dtype=torch.bool)
    for token_id in special_token_ids | {pad_token_id}:
        eligible &= input_ids.ne(token_id)
    selected = torch.bernoulli(
        torch.full(input_ids.shape, probability, device=input_ids.device)
    ).bool() & eligible
    unselected_rows = eligible.any(dim=1) & ~selected.any(dim=1)
    for row in torch.nonzero(unselected_rows, as_tuple=False).flatten().tolist():
        candidates = torch.nonzero(eligible[row], as_tuple=False).flatten()
        selected[row, candidates[torch.randint(len(candidates), (1,), device=input_ids.device)]] = True
    labels[~selected] = -100

    replace_with_mask = torch.bernoulli(
        torch.full(input_ids.shape, 0.8, device=input_ids.device)
    ).bool() & selected
    input_ids[replace_with_mask] = mask_token_id
    replace_with_random = (
        torch.bernoulli(torch.full(input_ids.shape, 0.5, device=input_ids.device)).bool()
        & selected
        & ~replace_with_mask
    )
    blocked = special_token_ids | {pad_token_id}
    safe_ids = torch.tensor(
        [token_id for token_id in range(vocab_size) if token_id not in blocked],
        dtype=torch.long,
        device=input_ids.device,
    )
    if safe_ids.numel() == 0:
        raise ValueError("vocabulary has no safe random replacement tokens")
    random_tokens = safe_ids[
        torch.randint(len(safe_ids), input_ids.shape, device=input_ids.device)
    ]
    input_ids[replace_with_random] = random_tokens[replace_with_random]
    return input_ids, labels

