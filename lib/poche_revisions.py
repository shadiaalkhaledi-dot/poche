# -*- coding: utf-8 -*-
"""Combine revisions: point clouds (and sheets' hand-added revisions) at one target revision.

Pure Python (no Revit), so it can be tested on its own. The button script reads the model and applies
what plan() returns. Nothing is copied: each existing cloud keeps its sketch, type, comments and the
revision tags attached to it; only its revision changes (RevisionCloud.RevisionId).
"""


def plan(revisions, clouds, sheet_extra, sources, target, sheets=None, held=()):
    """revisions: {rev_id: {"label", "issued"}}
    clouds: [{"id", "rev", "sheets": [sheet ids it can appear on]}]   (legend clouds already left out)
    sheet_extra: {sheet_id: [rev ids added by hand in Revisions on Sheet]}
    sources: rev ids to combine; target: the rev id they go into
    sheets: None = whole project, else only clouds that appear on these sheets (and those sheets' lists)
    held: rev ids that still have something this tool doesn't move (clouds in legends): never "emptied"

    Returns {"clouds": [cloud ids to move], "elsewhere": {cloud id: [other sheet ids it also shows on]},
             "extra": {sheet id: new hand-added list}, "unissue": [issued rev ids that must be opened],
             "emptied": [source rev ids left with no clouds and on no sheet list (whole project only)],
             "per_sheet": {sheet id: count of clouds moving there}}"""
    src = set(sources) - set([target])
    scope = None if sheets is None else set(sheets)
    move, elsewhere, per_sheet = [], {}, {}
    for c in clouds:
        if c["rev"] not in src:
            continue
        on = set(c["sheets"])
        if scope is not None and not (on & scope):
            continue
        move.append(c["id"])
        for s in on:
            per_sheet[s] = per_sheet.get(s, 0) + 1
        if scope is not None and on - scope:
            elsewhere[c["id"]] = sorted(on - scope)
    extra = {}
    for s, revs in sheet_extra.items():
        if scope is not None and s not in scope:
            continue
        if any(r in src for r in revs):
            new = []
            for r in revs:
                r = target if r in src else r
                if r not in new:
                    new.append(r)
            extra[s] = new
    touched = set(r for r in src if any(c["rev"] == r for c in clouds if c["id"] in set(move)))
    touched |= set(r for s in extra for r in sheet_extra[s] if r in src)
    unissue = [r for r in sorted(touched | (set([target]) if (move or extra) else set()))
               if revisions.get(r, {}).get("issued")]
    emptied = []
    if scope is None:
        moving = set(move)
        for r in sorted(src):
            left = [c for c in clouds if c["rev"] == r and c["id"] not in moving]
            on_lists = [s for s, revs in sheet_extra.items() if r in revs and s not in extra]
            if not left and not on_lists and r not in set(held):
                emptied.append(r)
    return {"clouds": move, "elsewhere": elsewhere, "extra": extra, "unissue": unissue,
            "emptied": emptied, "per_sheet": per_sheet}
