"""Stage 6 - report: monitoring dashboard (HTML) and a Markdown summary for the GitHub job page.

Run: python -m speedmap.mlops.report
"""

import html
import json

from speedmap.mlops.common import ALERTS, METRICS, REPORTS, now_utc, read_json


def _table(rows: list[dict], columns: list[str]) -> str:
    head = "".join(f"<th>{html.escape(c)}</th>" for c in columns)
    body = "".join(
        "<tr>" + "".join(f"<td>{html.escape(str(r.get(c, '')))}</td>" for c in columns) + "</tr>" for r in rows
    )
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def recent_alerts(limit: int = 10) -> list[dict]:
    path = ALERTS / "alerts.jsonl"
    if not path.exists():
        return []
    lines = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return lines[-limit:][::-1]


def main() -> None:
    quality = read_json(REPORTS / "data_quality.json")
    drift = read_json(REPORTS / "drift_report.json")
    monitoring = read_json(METRICS / "monitoring_metrics.json")
    training = read_json(METRICS / "training_history.json")
    evaluation = read_json(METRICS / "evaluation_metrics.json")
    perf = monitoring["performance"] or {}
    alerts = recent_alerts()

    cards = [
        ("New quarter", drift["new_quarter"]),
        ("Data quality", "PASS" if quality["passed"] else "FAIL"),
        ("Drifted features", f"{drift['drifted_feature_share']:.0%}"),
        ("Target PSI", f"{drift['target_psi']:.3f}"),
        # "in-sample": model production đã train trên chính quý này, không còn là sai số thực tế
        ("Production MAE on new quarter",
         f"{perf['live_mae']:.1f} Mbps" + (" (in-sample)" if perf.get("in_sample") else "") if perf else "n/a"),
        ("Candidate CV MAE", f"{training['cv']['mae']:.1f} Mbps"),
        ("Promote", "YES" if evaluation["promote"] else "NO"),
    ]
    page = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Speed model monitoring</title>
<style>body{{font-family:system-ui,sans-serif;margin:24px;color:#1d2a24;background:#fafbf8}}
.cards{{display:flex;flex-wrap:wrap;gap:12px}}.card{{background:#fff;border:1px solid #dfe5dc;border-radius:8px;padding:12px 16px;min-width:150px}}
.card b{{display:block;font-size:22px}}table{{border-collapse:collapse;margin:8px 0 24px;background:#fff}}
td,th{{border:1px solid #dfe5dc;padding:4px 8px;font-size:13px;text-align:left}}th{{background:#eef2ec}}</style></head><body>
<h1>Hanoi mobile speed model - monitoring</h1><p>Generated {now_utc()}</p>
<div class="cards">{''.join(f'<div class="card">{html.escape(k)}<b>{html.escape(str(v))}</b></div>' for k, v in cards)}</div>
<h2>Retraining decision</h2><p>{html.escape('; '.join(monitoring['reasons']) or 'no trigger')}</p>
{_table([{'gate': k, 'passed': v} for k, v in evaluation['gates'].items()], ['gate', 'passed'])}
<p>{html.escape(evaluation['comparison'])}</p>
<h2>Cross-validation (5 spatial folds)</h2>
{_table(training['folds'], ['fold', 'train_rows', 'test_rows_scored', 'mae', 'rmse', 'level_accuracy'])}
{_table([{'model': training['model'], **training['cv']}] + [{'model': k, **v} for k, v in training['baselines'].items()], ['model', 'mae', 'rmse', 'level_accuracy'])}
<h2>Data quality</h2>{_table(quality['checks'], ['check', 'passed', 'detail'])}
<h2>Drift (PSI threshold {drift['psi_threshold']})</h2>
{_table(drift['features'], ['feature', 'psi', 'ks_pvalue', 'reference_mean', 'new_mean', 'drifted'])}
<h2>Recent alerts</h2>{_table(alerts, ['time', 'type', 'message']) if alerts else '<p>None</p>'}
</body></html>"""
    (REPORTS / "monitoring_dashboard.html").write_text(page, encoding="utf-8")

    summary = [
        f"## Retraining pipeline - quarter {drift['new_quarter']}",
        "",
        "| Item | Value |",
        "| --- | --- |",
        *[f"| {k} | {v} |" for k, v in cards],
        f"| Retraining reasons | {'; '.join(monitoring['reasons']) or 'none'} |",
        f"| Comparison | {evaluation['comparison']} |",
        "",
        "Gates: " + ", ".join(f"{k} = {'pass' if v else 'fail'}" for k, v in evaluation["gates"].items()),
    ]
    (REPORTS / "summary.md").write_text("\n".join(summary) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
