"""Render the six Coast replays as a self-contained planning exercise."""

from pathlib import Path


def render(rows):
    template = Path(__file__).with_name("orders.html").read_text(encoding="utf-8")
    names = {"continue": "Keep building", "flagship": "Flagship first", "escort": "Escort first"}

    def money(value):
        return f"{'−' if value < 0 else ''}" + "$" + f"{abs(value) / 1e6:.2f}m"

    def panel(row):
        def milestone(ship):
            month = row[ship]
            return (f'<div class="ship"><span>{ship.title()}</span><div class="track">'
                    f'<i style="width:{100*month/42:.3f}%"></i></div><strong>M{month}</strong></div>')

        def mission(key, title, date):
            met = row[key]
            return (f'<div class="result {"yes" if met else "no"}"><span>{title} · {date}</span>'
                    f'<strong>{"Ready" if met else "Missed"}</strong></div>')

        plan = row["plan"]
        summary = {
            "continue": "Tern joins Gull in the yard. Combined work exceeds capacity by 150 tons. Both jobs slow down.",
            "flagship": "Pause Gull while Tern is repaired. Resume Gull in month 5. Start Kite in month 20.",
            "escort": "Pause Gull and start Kite now. Resume Gull in month 12. Kite and Tern cover the convoy together.",
        }
        answer = ('All three ships are ready by month 30.' if row['hulls30'] == 3
                  else 'Kite is refused in month 20. The second order in month 32 succeeds.')
        return f"""
        <article class="{plan} {row['rule']}">
          <h3>{names[plan]}</h3><p>{summary[plan]}</p>
          <div class="split">
            <div>
              <h4>After issuing orders · February 1910</h4>
              <dl><dt>Active work</dt><dd>{row['tons']:,} / {row['limit']:,} t</dd>
                  <dt>Vessel charges</dt><dd>{money(row['bill'])}</dd>
                  <dt>Closing cash</dt><dd>{money(row['cash'])}</dd></dl>
            </div>
            <div><h4>First return or entry into service</h4>
              {''.join(milestone(ship) for ship in ('tern', 'gull', 'kite'))}
            </div>
          </div>
          <div class="missions">{mission("convoy","Convoy screen","M13")}{mission("flagship","Flagship review","M19")}</div>
          <p>{answer} At month 30 you have <b>{row['hulls30']} ships</b> available and <b>{row['crew30']} crew</b> in reserve.
          Across 60 months, cash falls below zero in <b>{row['negative']} months</b>. Lowest close <b>{money(row['low'])}</b>.</p>
        </article>"""

    if {(r["rule"], r["plan"]) for r in rows} != {(rule, plan) for rule in ("reference", "gradual") for plan in names} or len(rows) != 6:
        raise ValueError("Expected all three plans under both rules")
    return template.replace("<!--PANELS-->", "\n".join(map(panel, rows)))
