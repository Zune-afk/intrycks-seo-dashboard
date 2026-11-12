"""PDF report of a competitor search (Competitors and gap, a client's Competitors tab, Saved reports), and the
competitors section the Site audit PDF reuses. The same rows as the screen (competitor_engine.analyse)."""

import pandas as pd

import competitor_engine as ce
import pdf_report as pr


def section(doc, record, title="Competitors"):
    """The competitors found, closest or most visible first, and the sites left out with the reason."""
    found = ce.analyse(record)
    doc.section(title, ce.describe(record))
    if ce.kind_of(record) == "overlap":
        overlap(doc, found)
    else:
        visibility(doc, found)
    left = found.get("left") or []
    if left:
        doc.heading(f"Left out ({len(left)})")
        doc.note("Sites that share keywords but aren't counted as competitors, with the reason.")
        doc.table(pd.DataFrame([{"Site": r["domain"], "Why it's left out": r["why"]} for r in left]),
                  widths={"Site": "34%"}, more_note="sites")
    return doc


def overlap(doc, found):
    target, client = found["target"], found["client_keywords"]
    where = "across the five markets" if found["markets"] > 1 else "in this country"
    if client:
        doc.text(f"{target} ranks for {pr.core.fmt_int(client)}{' or more' if found['estimated'] else ''} keywords "
                 f"{where}.")
    if client and client < ce.THIN:
        doc.note(f"{target} ranks for only {ce.plural(client, 'keyword')} {where}, so shared keywords say little "
                 "about who competes with it.")
    if not found["kept"]:
        doc.note("No close competitors: every site sharing keywords with this one is a directory, a giant site or a "
                 "weak match.")
        return
    best = max(r["match"] for r in found["kept"]) or 1
    df = pd.DataFrame([{
        "Competitor": r["domain"], "Match": r["match"] / best * 100, "Shared keywords": r["shared"],
        "Of the client's": r["share_of_client"], "Their keywords": r["theirs"], "Their traffic": round(r["traffic"])}
        for r in found["kept"]])
    doc.table(df, {"Match": "bar", "Shared keywords": "int", "Of the client's": "pct", "Their keywords": "int",
                   "Their traffic": "int"}, widths={"Competitor": "28%"}, more_note="competitors")
    doc.note("Match: how closely the two sites' Google keywords line up, shown against the closest competitor. "
             "Their traffic: estimated monthly organic visits.")


def visibility(doc, found):
    target, n, me = found["target"], found["searches"], found["client"]
    if not n:
        doc.note("None of the searches came back, so there's nothing to compare.")
        return
    mine = (f"{target} is in the top 10 for {me['top10']} of {ce.plural(n, 'search', 'searches')}, with a visibility "
            f"of {me['visibility']:.0f}%")
    if found["pack_known"]:
        mine += f", and in the map pack for {me['pack']}" if me["pack"] else ", and not in the map pack"
    doc.text(mine + ".")
    if not found["kept"]:
        doc.note("No competitors in these results: every site that showed up is a directory or a one-off.")
        return
    rows = []
    for r in found["kept"]:
        row = {"Competitor": r["domain"], "Visibility": r["visibility"], "Top 10": r["top10"], "Top 20": r["top20"],
               "Avg position": round(r["avg_position"], 1) if r["avg_position"] else None, "Best": r["best"]}
        if found["pack_known"]:
            row["Map pack"] = r["pack"]
        rows.append(row)
    doc.table(pd.DataFrame(rows), {"Visibility": "bar", "Top 10": "int", "Top 20": "int", "Avg position": "dec",
                                   "Best": "int", "Map pack": "int"},
              widths={"Competitor": "30%"}, more_note="competitors")
    doc.note("Visibility: where they rank across these searches. First place scores 100%, tenth 10%, page two 5%.")
    if found["pack_only"]:
        doc.heading("Map pack businesses without a website")
        doc.table(pd.DataFrame([{"Business": name, "Map pack": count} for name, count in found["pack_only"]]),
                  {"Map pack": "int"}, more_note="businesses")


def build(record):
    extra = record.get("extra") or {}
    target = pr.core.clean_domain(extra.get("target") or extra.get("domain")) or "Competitors"
    doc = pr.Report("Competitors", target, prepared_for=pr.client_name(target), data_date=record.get("created"),
                    subtitle=extra.get("country") or extra.get("scope"))
    for problem in record.get("problems") or []:
        doc.note(f"One market didn't load: {problem}")
    return section(doc, record, "Who competes in Google")


def file_name(record):
    extra = record.get("extra") or {}
    return pr.file_name("competitors", extra.get("target") or extra.get("domain"), record.get("created"))
