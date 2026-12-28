# Change log: reviewed_v1 annotation layer for translit_dev.jsonl

`translit_dev.jsonl` itself is never modified. Every change is a separate annotation entry. Status values follow ANNOTATION_GUIDELINES.md.
**No entry has been approved by a Kannada-language reviewer yet. The dataset is NOT validated.**

## v1.0-proposed (2026-12-25): proposals generated from the step-9000 dev error analysis

Source analysis: `PRISM/artifacts/eval/prism-s-v1/fusion_step9000_baseline/run_20261225T224307/error_analysis/`. Author: assistant (not a Kannada-language reviewer). Reviewer status for all entries: `pending_expert_review`.

| annotation | dev id (line) | English | original label | proposed action | proposed preferred | proposed added variants | justification |
|---|---|---|---|---|---|---|---|
| rv1-0001 | 769cc81d26f7 (42) | Australia | ಆಸ್ಪ್ರೇಲಿಯಾ | replace_preferred | ಆಸ್ಟ್ರೇಲಿಯಾ | — | Original ಆಸ್ಪ್ರೇಲಿಯಾ has ಸ್ಪ್ರ (s-p-r) where the English /str/ requires ಸ್ಟ್ರ; ಟ->ಪ is a recurring corruption pattern in this corpus. The same English word is labelled ಆಸ್ಟ್ರೇಲಿಯಾ in dev example 2fba337c6cbe (line 96). The corrupted string also occurs in the corpus (116x), so corruption is systematic; frequency was not used to decide. |
| rv1-0002 | 21e7b856dbc7 (48) | Petersburg | ಪೀಟರ್ಸ್ಬಗ್ | replace_preferred | ಪೀಟರ್ಸ್ಬರ್ಗ್ | — | Original ಪೀಟರ್ಸ್ಬಗ್ lacks the ರ್ of '-burg' (dropped reph/ra glyph). |
| rv1-0003 | 0a5a205bb488 (52) | Fintech | ಫೀನ್ಟೆಕ್ | add_accepted_variant | ಫೀನ್ಟೆಕ್ | ಫಿನ್ಟೆಕ್ | Original ಫೀನ್ಟೆಕ್ and system output ಫಿನ್ಟೆಕ್ differ only in short/long i. The original's long ī does not match the English short vowel of 'fin-', so its own status is marked uncertain; the reviewer decides which is preferred. |
| rv1-0004 | 9890eb867c66 (62) | Dwikhondito | ದ್ವೀಖೋಂದಿತೋ | add_accepted_variant | ದ್ವೀಖೋಂದಿತೋ | ದ್ವಿಖೋಂದಿತೋ | Bengali-origin word. Original ದ್ವೀ- and system output ದ್ವಿ- differ only in short/long i. Neither form occurs in the corpus frequency list, so there is no usage evidence either way. |
| rv1-0005 | 7285b133efdc (110) | Shoaib | ಶೊಯೆಬ್ | add_accepted_variant | ಶೊಯೆಬ್ | ಶೋಯೆಬ್ | Original ಶೊಯೆಬ್ and system output ಶೋಯೆಬ್ (attested 2x) differ only in short/long o. |
| rv1-0006 | 2b3ea9409f00 (126) | Darwinism | ಡಾರ್ವಿನಿಸಂನ | replace_preferred | ಡಾರ್ವಿನಿಸಂ | — | Original ಡಾರ್ವಿನಿಸಂನ is ಡಾರ್ವಿನಿಸಂ plus the genitive ending -ನ. The base form is the label of the same English word in dev example 670ed8bc050b (line 129). Note: the system output ಡಾರ್ವಿನಿಸಮ್ is still wrong under this proposal. |
| rv1-0007 | 79141a7c6225 (127) | Conditioning | ಕಂಡೀಷನಿಂಗ್ | add_accepted_variant | ಕಂಡೀಷನಿಂಗ್ | ಕಂಡಿಷನಿಂಗ್ | Original ಕಂಡೀಷನಿಂಗ್ and system output ಕಂಡಿಷನಿಂಗ್ differ only in short/long i (ಿ/ೀ). |
| rv1-0008 | bc9a983533d4 (128) | encoding | ಎನ್ನೋಡಿಂಗ್ | replace_preferred | ಎನ್ಕೋಡಿಂಗ್ | — | Original ಎನ್ನೋಡಿಂಗ್ reads 'ennoding'; the /k/ of 'encoding' is missing (ಕ->ನ substitution). |
| rv1-0009 | 594c93d23695 (170) | isotopic | ಐಸೊಟೋಪಿಕ್ | add_accepted_variant | ಐಸೊಟೋಪಿಕ್ | ಐಸೋಟೋಪಿಕ್ | Original ಐಸೊಟೋಪಿಕ್ and system output ಐಸೋಟೋಪಿಕ್ differ only in short/long o (ೊ/ೋ). |
| rv1-0010 | 2dede4bc2b47 (179) | Schrodinger | ಪ್ರೋಡಿಂಗರ್ | replace_preferred | ಶ್ರೋಡಿಂಗರ್ | — | Original ಪ್ರೋಡಿಂಗರ್ starts with /pr/; 'Schrödinger' starts with /ʃr/ (ಶ->ಪ substitution). |
| rv1-0011 | ec07998748d1 (182) | rotational | ರೊಟೇಷನಲ್ | add_accepted_variant | ರೊಟೇಷನಲ್ | ರೋಟೇಷನಲ್ | Same as 398f98a253f5 (system output ರಾಷನಲ್ stays wrong). |
| rv1-0012 | 41c121358d75 (194) | monoxide | ಮಾನಾಕೈಡ್ | unresolved | — | — | Original ಮಾನಾಕೈಡ್ lacks the /s/ of 'monoxide' (ಕ್ಸ expected). No observed spelling is proposed: the only STAIR attestation ಮಾನಾಕ್ಸೆಡ್ (n=1) looks corrupted too, and generated candidates (ಮನಾಕ್ಸೈಡ್, ಮೋನಾಕ್ಸೈಡ್, ಮೋನೋಕ್ಸೈಡ್) are listed for reference only. |
| rv1-0013 | 398f98a253f5 (196) | rotational | ರೊಟೇಷನಲ್ | add_accepted_variant | ರೊಟೇಷನಲ್ | ರೋಟೇಷನಲ್ | Original ರೊಟೇಷನಲ್ and the generated candidate ರೋಟೇಷನಲ್ differ only in short/long o. NOTE: the system output ರಾಷನಲ್ ('rational') is a different word and stays wrong under this proposal. |
| rv1-0014 | 949cb2707c1b (203) | rotational | ರೊಟೇಷನಲ್ | add_accepted_variant | ರೊಟೇಷನಲ್ | ರೋಟೇಷನಲ್ | Same as 398f98a253f5 (system output ರಾಷನಲ್ stays wrong). |
| rv1-0015 | 13279ff97e3b (278) | Mohan | ಮೋಹನ | add_accepted_variant | ಮೋಹನ | ಮೋಹನ್ | Original ಮೋಹನ (inherent final a) and system output ಮೋಹನ್ (final virama, attested 15x) are two conventions for the same personal name (context: 'Mohan Gudasimani'). |
| rv1-0016 | ca8b10460a05 (283) | Philostratus | ಫಿಲಸ್ಟೇಟಸ್ | unresolved | — | — | Original ಫಿಲಸ್ಟೇಟಸ್ lacks the /r/ of '-stratus' (ಸ್ಟ್ರ expected). No observed candidate is close enough to propose; generated candidates are listed for reference only. |
| rv1-0017 | 8918bf08a453 (303) | Audio | ಆಡಿಯೊ | add_accepted_variant | ಆಡಿಯೊ | ಆಡಿಯೋ | Original ಆಡಿಯೊ and system output ಆಡಿಯೋ differ only in short/long o (ೊ/ೋ); ಆಡಿಯೋ is attested 5x as a gloss of 'audio'. |
| rv1-0018 | 167d46148715 (304) | Range | ಶ್ರೇಣಿಗೆ | exclude_from_transliteration_metric | — | — | Original ಶ್ರೇಣಿಗೆ is the Kannada word ಶ್ರೇಣಿ ('range, series') with the dative ending -ಗೆ, i.e. a translation, not a transliteration of 'Range' (dev skeleton_similarity 0.75). Proposed: exclude from the transliteration metric unless the reviewer supplies a transliteration (system output ರೇಂಜ್ listed for reference). |
| rv1-0019 | fd24ffc825f7 (319) | Plan | ಪ್ಲ್ಯಾನ್ | add_accepted_variant | ಪ್ಲ್ಯಾನ್ | ಪ್ಲಾನ್ | Original ಪ್ಲ್ಯಾನ್ (ya-glide for English /æ/) and system output ಪ್ಲಾನ್ (attested 28x; the original is attested 5x) are two conventions for the English /æ/. |
| rv1-0020 | 5de3714c7189 (329) | Varanasi | ವಾರಣಾಸಿಯ | replace_preferred | ವಾರಣಾಸಿ | — | Original ವಾರಣಾಸಿಯ is the base form plus the genitive ending -ಯ; the English token has no case marker. STAIR also attests ವಾರಾಣಸಿ (n=1); it is listed for reference only, not proposed. |
| rv1-0021 | 9e80f9d0ed40 (342) | spondylosis | ಸ್ಪಾಂಡಿಲೈಟಿಸ್ | exclude_from_transliteration_metric | — | — | Same as 4da0d68da6d4: the original spells 'spondylitis', not 'spondylosis'. |
| rv1-0022 | 4da0d68da6d4 (343) | spondylosis | ಸ್ಪಾಂಡಿಲೈಟಿಸ್ | exclude_from_transliteration_metric | — | — | Original ಸ್ಪಾಂಡಿಲೈಟಿಸ್ spells 'spondylitis', a different medical term from the English token 'spondylosis' (dev skeleton_similarity 0.857). Proposed: exclude unless relabelled (system output ಸ್ಪಾಂಡಿಲೋಸಿಸ್ listed for reference). |
| rv1-0023 | 78bfa51dcdf0 (361) | Bagalkote | ಬಾಗಲಕೋಟೆಯ | replace_preferred | ಬಾಗಲಕೋಟೆ | — | Original ಬಾಗಲಕೋಟೆಯ is the base form plus the genitive ending -ಯ; the English token 'Bagalkote' carries no case/possessive marker, so the transliteration target is the base form. |
| rv1-0024 | 1d0aca01a252 (385) | Fernandez | ಫರ್ನಾಂಡಿಸ್ | add_accepted_variant | ಫರ್ನಾಂಡಿಸ್ | ಫರ್ನಾಂಡೀಸ್ | Original ಫರ್ನಾಂಡಿಸ್ and system output ಫರ್ನಾಂಡೀಸ್ (attested 6x) differ only in short/long i. STAIR also attests ಫೆರ್ನಾಂಡಿಸ್ (n=2); listed for reference only, not proposed. |

## Reviewer decisions

_None yet._ For each reviewed entry, append: date, reviewer, annotation id, decision (approved / approved_with_changes / rejected / needs_discussion), final values and reason. Do not edit the proposal rows above.
