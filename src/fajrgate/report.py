"""Human-readable dawn sheet: plain text and Arabic RTL HTML."""
from __future__ import annotations

import html

from .triage import ACTION_LABELS, CAUSE_LABELS

DISCLAIMER_EN = ("Screening/decision aid only - not an official warning. "
                 "Official meteorological warnings and eyes on the road override this sheet.")
DISCLAIMER_AR = ("أداة مساعدة للفرز واتخاذ القرار فقط - ليست تحذيرًا رسميًا. "
                 "تحذيرات الأرصاد الرسمية والنظر المباشر إلى الطريق تتقدّم على هذه الورقة.")


def _pct(p: float) -> str:
    return f"{100 * p:.0f}%"


def text_sheet(place: str, date: str, probs: dict, decisions: list[dict],
               filled: list[str] | None = None,
               model_fingerprint: str | None = None) -> str:
    lines = [f"FajrGate dawn sheet - {place} - {date or '(date not supplied)'}", "=" * 56]
    lines.append(f"  Valid for: {date}" if date else "  Valid for: date not supplied - do not reuse as a dated sheet")
    if model_fingerprint:
        lines.append(f"  Model fingerprint: {model_fingerprint}")
    for cause in ("dust", "fog", "rain"):
        en, ar = CAUSE_LABELS[cause]
        lines.append(f"  {en:<24} {_pct(probs[cause]):>4}   {ar}")
    lines.append("-" * 56)
    for d in decisions:
        lines.append(f"  {d['activity']:<13} -> {d['action_label_en']}")
        lines.append(f"  {'':<13}    {d['action_label_ar']}")
        if d["conflict"]:
            lines.append("    [!] Causes conflict - re-check observations at dawn.")
            lines.append("    [!] الأسباب متعارضة - أعد فحص المشاهدات عند الفجر.")
    if filled:
        lines.append(f"  Note: {len(filled)} input(s) filled from training medians: "
                     + ", ".join(filled[:8]) + ("..." if len(filled) > 8 else ""))
    lines.append("-" * 56)
    lines.append(DISCLAIMER_EN)
    lines.append(DISCLAIMER_AR)
    return "\n".join(lines)


def html_sheet(place: str, date: str, probs: dict, decisions: list[dict],
               filled: list[str] | None = None,
               model_fingerprint: str | None = None) -> str:
    rows = ""
    for cause in ("dust", "fog", "rain"):
        en, ar = CAUSE_LABELS[cause]
        p = probs[cause]
        rows += (f"<tr><td>{html.escape(ar)}</td><td>{html.escape(en)}</td>"
                 f"<td><div class='bar'><span style='width:{100*p:.0f}%'></span></div></td>"
                 f"<td>{_pct(p)}</td></tr>")
    cards = ""
    for d in decisions:
        conflict = ("<p class='warn'>الأسباب متعارضة - أعد فحص المشاهدات عند الفجر."
                    " Causes conflict - re-check at dawn.</p>") if d["conflict"] else ""
        cards += (f"<section class='card'><h2>{html.escape(d['activity'])}</h2>"
                  f"<p class='action'>{html.escape(d['action_label_ar'])}</p>"
                  f"<p>{html.escape(d['action_label_en'])}</p>{conflict}</section>")
    note = ""
    if filled:
        note = f"<p class='note'>{len(filled)} input(s) filled from training medians.</p>"
    return f"""<!DOCTYPE html>
<html lang="ar" dir="rtl"><head><meta charset="utf-8">
<title>FajrGate - {html.escape(place)} - {html.escape(date)}</title>
<style>
body{{font-family:system-ui,sans-serif;margin:2rem auto;max-width:44rem;padding:0 1rem;color:#1c2430}}
table{{width:100%;border-collapse:collapse}}td{{padding:.45rem .3rem;border-bottom:1px solid #dde3ea}}
.bar{{background:#e8edf3;border-radius:6px;height:14px;min-width:120px}}
.bar span{{display:block;height:14px;border-radius:6px;background:#b7791f}}
.card{{border:1px solid #dde3ea;border-radius:12px;padding:1rem;margin:1rem 0}}
.action{{font-size:1.25rem;font-weight:700}}.warn{{color:#9a3412}}.note{{color:#5b6b7c}}
footer{{color:#5b6b7c;font-size:.9rem;margin-top:2rem}}
</style></head><body>
<h1>ورقة فجر FajrGate</h1>
<p>{html.escape(place)} - {html.escape(date or '(date not supplied)')}</p>
<p>{('Valid for: ' + html.escape(date)) if date else 'Valid for: date not supplied - do not reuse as a dated sheet'}{(' | Model fingerprint: ' + html.escape(model_fingerprint)) if model_fingerprint else ''}</p>
<table>{rows}</table>
{cards}{note}
<footer><p>{html.escape(DISCLAIMER_AR)}</p><p dir="ltr">{html.escape(DISCLAIMER_EN)}</p></footer>
</body></html>"""
