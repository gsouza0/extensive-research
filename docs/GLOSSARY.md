All important keyword translation from Portuguese to English

## 1. Run Folder Files & Directories

Files and subdirectories created inside a run directory (e.g., `research/<slug>/`):

| Name | Meaning | Produced / Used By |
|---|---|---|
| `briefing.md` | Agreed run configuration, question or census rules, angles, limits, and progress log | Orchestrator, all workers |
| `brutos/` | Directory of raw search and caption JSON files (`r<N>-*.json`) | Search & caption workers |
| `brutos/r<N>-<familia>-<angulo>-<idiomas>.json` | Raw findings for round `N`, family, angle ID, and language tags | `buscador-academico.md`, `buscador-web.md` |
| `brutos/r<N>-experts-g<I>.json` | Raw text findings for round `N`, expert group `I` | `buscador-experts.md` |
| `brutos/r<N>-experts-video-g<I>.json` | Raw video/caption findings for round `N`, expert group `I` | `transcritor.md` |
| `verificacao/` | Directory of verifier and adversarial JSON files | `verificador.md`, `adversarial.md` |
| `verificacao/r<N>-lote-<I>.json` | Independent verification verdicts for round `N`, batch `I` | `verificador.md` |
| `verificacao/adv-r<N>-<I>.json` | Adversarial counterevidence, downgrades, and gaps for round `N`, slice `I` | `adversarial.md` |
| `transcricoes/` | Directory of extracted video caption text files (`<id>.txt`) | `yt_legenda.py` / `transcritor.md` |
| `candidatos.json` | Master deduplicated list of all candidate items across rounds | `consolidar.py` (`juntar`, `aplicar`) |
| `estado.json` | Run state: consolidated rounds, seen URLs/keys per round, novelty, completion date | `consolidar.py juntar`, delivery |
| `lotes-r<N>.json` | Ordered array of verification batches (`[[id, ...], ...]`) for round `N` | `consolidar.py juntar` |
| `claims.json` | Final retained claims array in `relatorio` mode (excludes `refutada`, `duplicata`, `ja_visto`) | `consolidar.py aplicar` |
| `linhas.json` | Final retained entity rows array in `censo` mode, sorted by `pontuacao` descending | `consolidar.py aplicar` |
| `linhas.csv` | Final retained entity rows exported as Excel-safe UTF-8 BOM CSV in `censo` mode | `consolidar.py aplicar` |
| `descartados.json` | Candidate items whose final verdict status is `refutada` | `consolidar.py aplicar` |
| `canais.json` | Domain yield summary (`por_dominio`) and declared search channels (`declarados`) | `consolidar.py aplicar` |
| `lacunas-r<N>.json` | Coverage assessment and actionable search gaps for round `N` | `critico.md` |
| `experts-candidatos-<I>.json` | Candidate experts discovered for language index `I` | `mapa-experts.md` (`levantar`) |
| `experts.json` | Curated, ranked expert list and exclusions | `mapa-experts.md` (`curar`) |
| `relatorio.md` | Final report or census summary in the chosen output language | `sintetizador.md` |
| `fontes.md` | Inventory of sources supporting retained findings | `sintetizador.md` |
| `canais.md` | Human-readable summary of attempted channels, yields, and failures | `sintetizador.md` |

Skill package directories: `papeis/` (worker role prompts), `fluxos/` (Claude Code Workflow scripts), `adaptadores/` (harness adapters), `references/` (briefing guide), `scripts/` (Python utilities).

---

## 2. Modes, Efforts & Source Families

| Term | Meaning | Where Used |
|---|---|---|
| `relatorio` | Report mode (source-linked claims answering a question) | `briefing.md`, `SKILL.md`, `consolidar.py --modo` |
| `censo` | Census mode (one row per entity across a defined universe) | `briefing.md`, `SKILL.md`, `consolidar.py --modo` |
| `rapido` | Quick effort preset (1 round, no critic) | `references/briefing.md` |
| `padrao` | Standard effort preset (default, up to 2 rounds) | `references/briefing.md` |
| `exaustivo` | Exhaustive effort preset (up to 4 rounds, split by language) | `references/briefing.md` |
| `academica` | Academic source family (papers, preprints, reviews) | `SKILL.md`, `papeis/`, `fluxos/` |
| `web` | Web source family (official docs, datasets, commentary) | `SKILL.md`, `papeis/`, `fluxos/` |
| `experts` | Experts source family (expert publications and optional video) | `SKILL.md`, `papeis/`, `fluxos/` |

---

## 3. Raw Evidence Format (`papeis/_formato.md` & `brutos/*.json`)

### Top-level keys

| Key | Meaning |
|---|---|
| `familia` | Source family (`"academica"`, `"web"`, `"experts"`) |
| `angulo` | Search angle ID (e.g., `"a1"`, `"a2"`, or gap ID `"r2l1"`) |
| `agente` | Worker label string (e.g., `"web:a2:en"`) |
| `consultas` | List of search queries as submitted |
| `itens` | List of candidate claim items (`relatorio`) or entity items (`censo`) |
| `canais` | List of attempted channel records |
| `notas` | Notes on missing evidence, coverage gaps, or next-round leads |

### Item keys (`itens[]`)

| Key | Mode | Meaning |
|---|---|---|
| `afirmacao` | `relatorio` | Testable claim statement (used as deduplication key after whitespace normalization) |
| `angulo` | `relatorio` | Search angle ID associated with the claim |
| `confianca` | `relatorio` | Finder confidence level (`"alta"`, `"media"`, `"baixa"`) |
| `nome` | `censo` | Entity name (fallback deduplication key when `chave` is omitted) |
| `chave` | `censo` | Optional stable disambiguating key for the entity |
| `campos` | `censo` | Object mapping requested census column names to values |
| `motivo_inclusao` | `censo` | Reason the entity satisfies the census inclusion criteria |
| `fontes` | Both | Non-empty list of source objects supporting the item |
| `notas` | Both | Optional item-level notes |
| `videos` | Experts | Optional list of selected video URLs returned by `buscador-experts.md` |

Confidence values (`confianca`): `alta` (high), `media` (medium), `baixa` (low).

### Source object keys (`fontes[]`)

| Key | Meaning |
|---|---|
| `url` | Source URL (required, non-empty) |
| `titulo` | Source title |
| `autor` | Author(s) |
| `data` | Publication date (ISO date or year; empty if unknown) |
| `tipo` | Source classification: `"primaria"` (primary) or `"secundaria"` (secondary) |
| `idioma` | Language tag (e.g., `"en"`, `"pt"`) |
| `trecho` | Short quotation supporting the finding |
| `timestamp` | Spoken-passage timestamp for video/audio transcripts |

### Channel object keys (`canais[]`)

| Key | Meaning |
|---|---|
| `canal` | Channel, index, or site name |
| `url_base` | Base URL of the channel |
| `como` | Access method (e.g., `"html"`, `"pdf"`, `"search"`, `"html+pdf"`) |
| `resultado` | Outcome (`"zero"` in `_formato.md`; runs also record `"ok"`, `"parcial"`, `"bloqueado"`, `"nao_tentado"`, `"nao_aberto"`, `"ilegivel"`, `"erro"`) |
| `nota` | Coverage or access-limitation details |

---

## 4. Verification & Adversarial Format (`papeis/verificador.md`, `papeis/adversarial.md`)

### Top-level keys (`verificacao/*.json`)

| Key | Meaning |
|---|---|
| `lote` | Zero-based batch index (integer) |
| `vereditos` | List of verdict objects (all assigned IDs for `verificador.md`; downgrades/caveats only for `adversarial.md`) |
| `faltando` | (`adversarial.md`) List of open gaps/missing counterevidence (often objects with `lacuna` and `url`) |
| `nota` | (`adversarial.md`) Optional batch-level summary note |

### Verdict object keys (`vereditos[]`)

| Key | Meaning |
|---|---|
| `id` | Candidate ID (e.g., `"c0001"`) |
| `status` | Verdict status (see values below) |
| `nota` | What was checked, counterevidence found, or why verification failed |
| `fonte_primaria` | Primary source URL checked (empty string if none found) |
| `antiga` | Boolean: `true` if evidence is older than the briefing's freshness threshold (default 24 months) |
| `fonte_unica_secundaria` | Boolean: `true` if supported only by secondary source(s) |
| `duplicata_de` | (`verificador.md`) Optional canonical candidate ID if the item is a true duplicate |
| `campos` | (`verificador.md`, `censo`) Corrected or newly filled entity column values |
| `pontuacao` | (`verificador.md`, `censo`) Numeric relevance score from `0` to `10` |
| `pontuacao_motivo` | (`verificador.md`, `censo`) Reason for the assigned `pontuacao` |

### Status values (`status`)

| Value | Meaning | Origin |
|---|---|---|
| `confirmada` | Confirmed by an opened primary source supporting the statement as written | `verificador.md`, `adversarial.md` |
| `plausivel` | Plausible: backed by accessible secondary evidence or partial primary support (also used in `censo` when adversarial marks `refutada`) | `verificador.md`, `adversarial.md`, `consolidar.py` |
| `refutada` | Refuted by contradicting evidence or clear failure of census criteria (moved to `descartados.json`) | `verificador.md`, `adversarial.md` |
| `nao_verificada` | Unverified: no accessible source established support or contradiction (also default when no verdict exists) | `verificador.md`, `consolidar.py` |
| `duplicata` | Merged into canonical item via `duplicata_de` (excluded from final outputs) | `consolidar.py aplicar` |
| `ja_visto` | Excluded because item matched `--ja-vistos` with `--ja-vistos-modo excluir` | `consolidar.py aplicar` |

---

## 5. `consolidar.py` Outputs & CLI

### `candidatos.json`, `claims.json`, `linhas.json`, `descartados.json`

`claims.json`, `linhas.json`, and `descartados.json` contain filtered candidate objects from `candidatos.json` with internal `_`-prefixed keys (such as `_chave`) stripped.

| Key | Meaning |
|---|---|
| `id` | Stable sequential candidate ID (`"c0001"`, `"c0002"`, …) |
| `_chave` | Internal normalized deduplication key (present only in `candidatos.json`) |
| `rodada` | Round number in which the candidate was first added |
| `tocado_em` | List of round numbers in which the candidate was added or updated (new source URL or filled `campos`) |
| `origens` | Provenance list: `[{"familia", "angulo", "arquivo"}, ...]` |
| `vizinhos_anteriores` | Optional list of up to 5 similar candidate IDs from earlier rounds for duplicate comparison |
| `ja_visto` | Optional already-seen marker (`"marcar"` or `"excluir"`) set when `--ja-vistos` matches |
| `pontuacao` | (`censo`) Numeric relevance score (`0`–`10`) applied from verifier verdict |
| `pontuacao_motivo` | (`censo`) Justification for `pontuacao` |
| `veredito` | Applied verdict object (see keys below) |

### Applied verdict object (`veredito` inside `candidatos.json` / final outputs)

| Key | Meaning |
|---|---|
| `status` | Final status (`confirmada`, `plausivel`, `refutada`, `nao_verificada`, `duplicata`, or `ja_visto`) |
| `nota` | Verifier note |
| `fonte_primaria` | Primary source URL from the verifier |
| `antiga` | Stale-evidence boolean flag |
| `fonte_unica_secundaria` | Sole-secondary-source boolean flag |
| `por` | Filename of the verifier output that supplied this verdict (e.g., `"r1-lote-0.json"`) |
| `duplicata_de` | Optional canonical candidate ID when `duplicata_de` was set |
| `contestada` | (`censo`) Adversarial note recorded when an adversarial reviewer marked `refutada` (row kept as `plausivel`) |
| `adversarial` | List of adversarial review entries: `[{"status", "nota", "fonte_nao_verificada", "por"}, ...]` |

Inside `veredito.adversarial[]`, `fonte_nao_verificada` stores the adversarial reviewer's `fonte_primaria` URL (treated as unverified counterevidence until independently checked in a later round).

### `estado.json`

| Key | Meaning |
|---|---|
| `rodadas` | List of consolidated round summaries (`rodada`, `brutos`, `itens_tocados`, `novidade`) |
| `rodadas[].rodada` | Round number |
| `rodadas[].brutos` | Number of raw files read in that round |
| `rodadas[].itens_tocados` | Number of touched (new/updated, non-excluded) candidates in that round |
| `rodadas[].novidade` | Novelty fraction (rounded to 3 decimal places): new source URLs in `relatorio`, new entity keys in `censo` |
| `vistos_por_rodada` | Map keyed by round string (`"1"`, `"2"`, …) storing `urls` (normalized seen URLs) and `chaves` (seen keys) |
| `urls_vistas`, `chaves_vistas` | Legacy round-1 flat lists (automatically migrated into `vistos_por_rodada["1"]`) |
| `concluida` | Completion date (`YYYY-MM-DD`) written when the final report is delivered |

### `lotes-r<N>.json`

JSON array of batches (`[["c0001", "c0002", ...], [...]]`), where each inner array holds candidate IDs grouped by similarity (`parecidos`) up to `--lote` size.

### `linhas.csv` (`censo` mode only)

UTF-8 BOM CSV with columns: `id`, `nome`, `pontuacao`, `status`, `<each key in campos>`, `fonte` (first `primaria` URL or first source URL), `motivo_inclusao`, `pontuacao_motivo`, `contestada`.

### `canais.json`

| Key | Meaning |
|---|---|
| `por_dominio` | Map keyed by domain name (sorted by `itens` descending) with `itens` count and per-status counts |
| `declarados` | Combined list of `canais` objects from all `brutos/*.json`, each tagged with `arquivo` (raw filename) |

### CLI subcommands, flags & stdout summaries (`consolidar.py`)

| Token | Meaning |
|---|---|
| `juntar` | Subcommand: consolidate round `N`, compute novelty, update `estado.json` / `candidatos.json`, emit `lotes-r<N>.json` |
| `aplicar` | Subcommand: replay `verificacao/*.json`, resolve duplicates, write `claims.json` or `linhas.json`/`linhas.csv`, `descartados.json`, `canais.json` |
| `--dir` | Run directory path |
| `--rodada` | Round number (positive integer) |
| `--modo` | Mode (`relatorio` or `censo`) |
| `--lote` | Maximum verification batch size (default `8`) |
| `--ja-vistos` | Path to a previously-seen list (optional sections `## URLS`, `## IDS`, `## CHAVES`) |
| `--ja-vistos-modo` | Handling for matched items: `marcar` (mark only, default) or `excluir` (exclude from verification and finals) |
| `total`, `tocados`, `ja_vistos`, `novidade`, `brutos`, `invalidos`, `lotes` | JSON keys printed to stdout by `juntar` (`invalidos` = invalid raw files/items) |
| `finais`, `descartados`, `por_status`, `vereditos_sem_candidato`, `invalidos` | JSON keys printed to stdout by `aplicar` (`vereditos_sem_candidato` = verdict IDs missing from `candidatos.json`) |

---

## 6. Other Run Files (Critic, Expert Map & Video Captions)

| File | Keys / Values | Meaning |
|---|---|---|
| `lacunas-r<N>.json` (`critico.md`) | `saturado`, `comentario`, `lacunas` (`familia`, `descricao`, `por_que`) | Saturation flag (`true`/`false`), coverage commentary, and prioritized actionable gaps |
| `experts-candidatos-<I>.json` (`mapa-experts.md`) | `candidatos` (`nome`, `linha`, `idioma`, `evidencias` [`tipo`, `url`, `descricao`], `onde_publica` [`tipo`, `url`]) | Discovered expert candidates (`linha`: `academia`, `industria`, `comunidade`) |
| `experts.json` (`mapa-experts.md`) | `experts` (`nome`, `linha`, `idioma`, `por_que`, `onde_publica`, `do_usuario`), `descartados` | Ranked curated experts (`do_usuario` = user-nominated boolean) and excluded names |
| `yt_legenda.py` / `transcricoes/*.txt` | `TITULO`, `CANAL`, `DATA`, `DURACAO_S`, `URL`, `CAPITULOS`, `DESCRICAO`, `LEGENDA`, `SEM_TRANSCRICAO`, `ERRO_BUSCA` | Metadata headers and status markers for YouTube search (`--buscar`) and caption extraction |
