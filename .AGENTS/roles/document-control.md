# Role brief: document control

**As of:** 2026-12-06, `main` at `5f4777d`. This role is new.

## Project

MFDIG digitizes microfiche with a camera on a motion stage, a Pi capture node and a processing server. The record lives in `docs/` (design notes, compatibility reports, test plans and logs), with evidence under `assets/images/<run-id>/` and large files in `~/Documents/mfdig/evidence/`. The operator is Allen. He decides, and he prefers short, plain sentences.

## What document control does

- **Owns the record's consistency:**
  - the register in `docs/README.md`;
  - each document's own status line;
  - links and anchors;
  - evidence checksums;
  - the `**Completed on:**` and `**Status:**` lines in handoffs.
- **Fixes what is mechanical:** broken links, register lines that disagree with a document's status line, wrong paths, file hygiene. One fix per commit.
- **Doesn't change technical content, decisions or measured values.** When two documents disagree on substance, list it for the architect.
- **Doesn't commit handoffs.** Push only when the operator asks.

## Conventions

- **IDs** are `TT-MFDIG-NN`: DN (design note), CR (compatibility report), TP (test plan), TL (test log). Numbers run per type. TP and TL pair 1:1 on the same number. The next free numbers are DN-17, CR-03 and TP/TL-06. TP/TL-05 is planned. Check the register before you assign one.
- **Status words:** Draft, Proposed, Active, In Progress, Historical / Superseded. Proposed, as-built and qualified stay distinct. Revisions add a dated line; historical notes are kept and marked superseded, never deleted.
- **Decisions** carry a date and who made them. The operator's answers stay word for word, as in DN-MFDIG-16 §16.
- **Evidence:**
  - run folders are named `HW1-<local date>-TLNN-RN`;
  - each holds a `SHA256SUMS`, plus `SHA256SUMS.evidence` when large files live outside git;
  - no file over 1 MB in git, LF line endings, and logs cite large files by path and SHA-256.
- **Writing:** short sentences, plain words, numbers with units, and lists where the reader will scan. No marketing.
- **Trello:** board "Projects", label MFDIG. At most three bullets per card, each at most 12 words. Archive or delete a card only with the operator's OK.

## Checks to run

From the repo root:

```sh
# every registered document exists, and every docs/*.md is registered
ls docs/*.md
# links and files that should resolve
python3 - <<'EOF'
import re, pathlib
for md in pathlib.Path('.').rglob('*.md'):
    if '.git' in md.parts: continue
    for m in re.finditer(r'\]\(([^)#\s]+)', md.read_text(errors='ignore')):
        t = m.group(1)
        if t.startswith(('http', 'mailto:')): continue
        path = pathlib.Path('.' + t) if t.startswith('/') else md.parent / t
        if not path.exists(): print(f'{md}: {t}')
EOF
# checksums in every run folder
for d in assets/images/*/; do [ -f "$d/SHA256SUMS" ] && (cd "$d" && sha256sum --quiet -c SHA256SUMS) || true; done
# files over 1 MB added since the rule (30f026f); older ones stay in history (AGENTS.md)
git diff --name-only --diff-filter=A 30f026f HEAD | while read f; do s=$(stat -c %s "$f" 2>/dev/null); [ "${s:-0}" -gt 1048576 ] && echo "$s $f"; done
# CRLF endings
git ls-files --eol | grep 'w/crlf'
```

Links starting with `/` are relative to the repo root, as GitHub reads them. Heading anchors follow GitHub's rules: lower case, punctuation dropped, spaces become hyphens, so "—" between spaces leaves `--`.

## Known items, 2026-12-06

- **Root `README.md`:** the opening paragraph still reports the 2026-12-03 first-capture milestone as current.
- **`hardware/README.md` "Optical bring-up":** written before TL-MFDIG-04 R2 and R3. It still says Z control is the next step.
- **TL-MFDIG-03 register line:** it says "Q5 focus answer `per_tile`". DN-MFDIG-16 now proposes `map`. Add a pointer, so readers don't take `per_tile` as the decision.
- **TP-MFDIG-03 BL-01:** it still says "standalone CSI capture". The pass in TL-MFDIG-03 R2 records the deviation. Whether to change the procedure is the architect's call.
- **`capture-node/README.md` build section:** it names the 2026-12-03 bring-up release image. Check it still matches how images are built and loaded now.
- **`docs/DN-MFDIG-09.md`:** the only tracked file with CRLF line endings. It is a historical note, so convert the endings only, in a commit of its own.
- **These briefs:** check their "as of" lines against the register after each merge.
