"""Build a private, offline candidate review. Run after the independent pass."""
from html import escape as esc

from evaluate import POSITIVE
from validate import ROOT, pilot

TITLES = {
    "2026-us-ai-chip-export-rules": "Chip exports",
    "2026-ai-buildout-financing": "AI financing",
    "2026-us-excess-capacity-tariffs": "Tariff proposals",
    "2026-nvidia-sec-and-leadership": "NVIDIA inquiry",
}
LABELS = {"A": "Company event", "B": "Business exposure", "C": "Context", "D": "Unconfirmed"}


def comparison(row):
    if row["grade"] in POSITIVE:
        return "Already named" if row["previously_named"] else "New candidate"
    return "Recheck" if row["previously_named"] else "Outside scope"


def render():
    universe, docs, rows = pilot()
    page = (ROOT / "review.html").read_text(encoding="utf-8")
    matrix, details = [], []
    for company in universe["companies"]:
        symbol = company["symbol"]
        cells = []
        for event in universe["events"]:
            row = rows[symbol, event]
            tag = esc(symbol + "-" + event)
            grade = row["grade"]
            status = comparison(row)
            marker = {"New candidate": "+", "Recheck": "?"}.get(status, "")
            title = esc(symbol) + " · " + TITLES[event]
            cells.append(
                f'<td><a class="{grade}" href="#{tag}" aria-label="{title}, '
                f'{LABELS[grade]}, {status}">{grade}{marker}</a></td>'
            )
            sources = []
            for key in row["sources"]:
                doc = docs[key]
                sources.append(
                    f'<li><a href="{esc(doc["url"])}" target="_blank" rel="noopener noreferrer">'
                    f'{esc(key)} · {esc(doc["date"])} ↗</a> · {esc(doc["locator"])}'
                    f'<br>{esc(doc["fact"])}</li>'
                )
            details.append(
                f'<article id="{tag}" tabindex="-1"><small>{grade} · {LABELS[grade]} · {status}</small>'
                f'<h2>{title}</h2><p>{esc(row["reason"])}</p>'
                f'<p><b>Limit</b> {esc(row["limitation"])}</p>'
                f'<p><b>Recheck</b> {esc(row["recheck"])}</p>'
                f'<h3>Source notes</h3><ul>{"".join(sources)}</ul><a href="#matrix">Back to table ↑</a></article>'
            )
        matrix.append(f'<tr><th scope="row">{esc(symbol)}</th>{"".join(cells)}</tr>')
    headings = "".join(f'<th scope="col">{TITLES[event]}</th>' for event in universe["events"])
    counts = {status: sum(comparison(r) == status for r in rows.values())
              for status in ("Already named", "New candidate", "Recheck")}
    return (page.replace("<!--date-->", esc(universe["as_of"]))
            .replace("<!--counts-->", f'{counts["Already named"]} already named (unreviewed) · {counts["New candidate"]} new '
                    f'· {counts["Recheck"]} to recheck')
            .replace("<!--headings-->", headings)
            .replace("<!--matrix-->", "".join(matrix))
            .replace("<!--details-->", "".join(details)))


if __name__ == "__main__":
    path = ROOT / "report.html"
    path.write_text(render(), encoding="utf-8")
    print(path)
