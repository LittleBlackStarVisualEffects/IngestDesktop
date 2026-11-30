"""Fuzzy fallback for Auto-Assign: suggest AYON folders/tasks when the exact name match fails.

Vendors rarely spell shot names the way the AYON project does: SH0010, sh010,
010_0010, ABC_sh010, sh_010... This module scores AYON folders against the name
parsed from a vendor file and returns the best candidates, so the GUI can either
assign the clear winners or ask the artist to confirm.

How a name is compared:
  * it is cut into letter runs and number runs, lowercased: "ABC_sh0010" -> abc sh 10
    (numbers lose their leading zeros, so sh010 == SH0010 == sh_10)
  * numbers decide: if both names have numbers and none of them agree, the score is
    capped low - sh010 and sh020 differ by one character but are different shots
  * the folder's path numbers count too, so "010_0020" finds /sq010/sh0020
  * otherwise a plain text similarity (difflib) of the cut-up names.

No Qt here.
"""
import re
from difflib import SequenceMatcher

_TOKEN = re.compile(r"[a-z]+|\d+")

EXACT_NORMALIZED = 0.97   # same tokens, only case/zeros/separators differ
NUMBERS_EQUAL = 0.9       # same numbers, letters differ (sh010 vs shot010)
PATH_NUMBERS = 0.92       # the name's numbers are the folder path's numbers (010_0020 -> sq010/sh0020)
NUMBER_CONFLICT_CAP = 0.35


def tokens(text):
    """'ABC_sh0010-v2' -> ['abc', 'sh', '10', 'v', '2']"""
    out = []
    for t in _TOKEN.findall((text or "").lower()):
        out.append(str(int(t)) if t.isdigit() else t)
    return out


def _numbers(toks):
    return [t for t in toks if t.isdigit()]


def _in_order(needle, hay):
    """True if every item of needle appears in hay in the same order."""
    it = iter(hay)
    return all(any(n == h for h in it) for n in needle)


def score(query, name, path=""):
    """0..1 similarity of a parsed vendor name to an AYON folder name (and its path)."""
    q, n = tokens(query), tokens(name)
    if not q or not n:
        return 0.0
    if q == n:
        return EXACT_NORMALIZED

    seq = SequenceMatcher(None, " ".join(q), " ".join(n)).ratio()
    qn, nn = _numbers(q), _numbers(n)
    pn = _numbers(tokens(path))

    if qn and nn:
        if not set(qn) & set(nn):
            return min(seq, NUMBER_CONFLICT_CAP)
        if pn and len(pn) > 1 and (qn == pn or qn[-len(pn):] == pn):
            return max(seq, PATH_NUMBERS)
        if qn == nn:
            return max(seq, NUMBERS_EQUAL)
        if _in_order(nn, qn):
            # the folder's numbers are all in the name, plus extra ones (a project code...)
            return max(seq, 0.6 + 0.25 * len(nn) / len(qn))
        return min(seq, 0.6)
    return seq


def folder_candidates(query, folders, top=5, min_score=0.5):
    """Best AYON folders for a parsed name.

    folders: dicts with name, label, path (and tasks) - as in the AYON tree.
    Returns [(score, folder), ...], best first, at most `top`, none below min_score."""
    scored = []
    for f in folders:
        path = f.get("path") or ""
        s = max(score(query, f.get("name") or "", path),
                score(query, f.get("label") or "", path) if f.get("label") else 0.0)
        if s >= min_score:
            scored.append((round(s, 3), f))
    scored.sort(key=lambda sf: (-sf[0], sf[1].get("path") or ""))
    return scored[:top]


def task_candidates(task_name, tasks, min_score=0.5):
    """Tasks of a folder ordered by how well they fit task_name: [(score, task), ...].

    Every task is returned (the artist may want any of them); the best guess is first.
    With no task_name the folder's own order is kept, score 0."""
    if not task_name:
        return [(0.0, t) for t in tasks]
    want = (task_name or "").lower()
    out = []
    for t in tasks:
        nm, lb, ty = ((t.get(k) or "").lower() for k in ("name", "label", "type"))
        if want in (nm, lb):
            s = 1.0
        else:
            s = max(SequenceMatcher(None, want, nm).ratio(),
                    SequenceMatcher(None, want, lb).ratio() if lb else 0.0,
                    0.7 if want == ty else 0.0)
        out.append((round(s, 3), t))
    out.sort(key=lambda st: -st[0])
    return out


def pick_task(task_name, tasks, fallback_first=False, min_score=0.6):
    """Best task for task_name, or the first task when fallback_first, else None."""
    cands = task_candidates(task_name, tasks)
    if cands and cands[0][0] >= min_score:
        return cands[0][1]
    return tasks[0] if (fallback_first and tasks) else None


def is_clear_winner(cands, threshold=0.9, margin=0.08):
    """True if the best candidate is good enough to assign without asking."""
    if not cands or cands[0][0] < threshold:
        return False
    return len(cands) == 1 or cands[0][0] - cands[1][0] >= margin

