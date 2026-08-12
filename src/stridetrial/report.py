"""Offline JSON and single-file HTML reporting."""

from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any

from .types import JsonObject

VERDICT_ZH = {
    "INVALID_DESIGN": "实验设计无效",
    "INSUFFICIENT_EVIDENCE": "证据不足",
    "SUPPORTED_IMPROVEMENT": "支持候选方案有改进",
    "PROMISING_BUT_CONFOUNDED": "结果可期待，但仍有混杂因素",
    "SUPPORTED_REGRESSION": "支持候选方案发生退步",
    "PROMISING": "有改进迹象，暂不能定案",
    "INCONCLUSIVE": "当前结果无法判断",
}


def _format_number(value: Any, digits: int = 4) -> str:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return "不可用"
    return f"{float(value):.{digits}f}"


def _effect_chart(primary: JsonObject) -> str:
    effects = primary.get("pair_effects", [])
    if not isinstance(effects, list) or not effects:
        return '<p class="muted">没有可绘制的完整配对。</p>'
    values = [float(item["improvement"]) for item in effects if isinstance(item, dict)]
    maximum = max(max(abs(value) for value in values), 1e-9)
    rows: list[str] = []
    for item, value in zip(effects, values, strict=True):
        if not isinstance(item, dict):
            continue
        width = 45.0 * abs(value) / maximum
        x = 50.0 if value >= 0 else 50.0 - width
        color = "#16876f" if value >= 0 else "#c04a43"
        block = html.escape(str(item.get("block", "")))
        rows.append(
            f'<div class="effect-row"><span>{block}</span><div class="effect-track">'
            f'<i class="zero"></i><i class="bar" style="left:{x:.2f}%;width:{width:.2f}%;'
            f'background:{color}"></i></div><strong>{value:+.4f}</strong></div>'
        )
    return "".join(rows)


def _audit_rows(items: Any) -> str:
    if not isinstance(items, list) or not items:
        return '<tr><td colspan="3">未发现设计告警</td></tr>'
    rows: list[str] = []
    labels = {"error": "错误", "warning": "警告", "info": "信息"}
    for item in items:
        if not isinstance(item, dict):
            continue
        severity = str(item.get("severity", "info"))
        evidence = item.get("evidence", [])
        evidence_text = "；".join(str(value) for value in evidence) if isinstance(evidence, list) else ""
        rows.append(
            f'<tr><td><span class="pill {html.escape(severity)}">'
            f'{labels.get(severity, severity)}</span></td>'
            f'<td><code>{html.escape(str(item.get("id", "")))}</code><br>'
            f'{html.escape(str(item.get("message", "")))}</td>'
            f'<td>{html.escape(evidence_text) or "无"}</td></tr>'
        )
    return "".join(rows)


def render_html(payload: JsonObject) -> str:
    experiment = payload.get("experiment", {})
    primary = payload.get("primary_analysis", {})
    verdict = payload.get("verdict", {})
    audit = payload.get("design_audit", {})
    next_experiment = payload.get("next_experiment", {})
    code = str(verdict.get("code", "INCONCLUSIVE"))
    if code == "SUPPORTED_IMPROVEMENT":
        verdict_class = "good"
    elif code in {"INVALID_DESIGN", "SUPPORTED_REGRESSION"}:
        verdict_class = "bad"
    else:
        verdict_class = "warn"
    unit = html.escape(str(primary.get("unit", "")))
    unit_suffix = f" {unit}" if unit else ""
    threshold = _format_number(experiment.get("minimum_practical_effect"))
    raw_json = html.escape(json.dumps(payload, ensure_ascii=False, indent=2))
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>StrideTrial 实验判定报告</title>
<style>
:root{{--ink:#17201e;--muted:#64706d;--paper:#f5f2e9;--card:#fffdf8;--line:#d9d4c7;--green:#16876f;--red:#c04a43;--amber:#a96c16}}
*{{box-sizing:border-box}} body{{margin:0;background:var(--paper);color:var(--ink);font:15px/1.65 system-ui,-apple-system,"Segoe UI","Microsoft YaHei",sans-serif}}
main{{max-width:1040px;margin:0 auto;padding:44px 22px 80px}} h1{{font-size:34px;line-height:1.15;margin:8px 0}} h2{{font-size:20px;margin:0 0 15px}} p{{margin:8px 0}} code{{font-family:ui-monospace,SFMono-Regular,Consolas,monospace;font-size:.9em}}
.eyebrow{{color:var(--green);font-weight:700;letter-spacing:.08em}} .muted{{color:var(--muted)}} .hero{{display:grid;grid-template-columns:1.5fr 1fr;gap:18px;margin:25px 0}}
.card{{background:var(--card);border:1px solid var(--line);border-radius:15px;padding:22px;box-shadow:0 8px 26px #29302d0a}} .verdict{{border-top:5px solid var(--amber)}} .verdict.good{{border-top-color:var(--green)}} .verdict.bad{{border-top-color:var(--red)}}
.verdict .code{{font-size:12px;color:var(--muted)}} .verdict .title{{font-size:25px;font-weight:750;margin:4px 0}} .grid{{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:18px 0}} .metric{{background:#fff;border:1px solid var(--line);border-radius:12px;padding:15px}} .metric span{{display:block;color:var(--muted);font-size:13px}} .metric strong{{display:block;font-size:22px;margin-top:4px}}
.effect-row{{display:grid;grid-template-columns:78px 1fr 82px;gap:10px;align-items:center;margin:11px 0}} .effect-row strong{{font-variant-numeric:tabular-nums;text-align:right}} .effect-track{{height:13px;position:relative;background:#eeeae0;border-radius:7px;overflow:hidden}} .effect-track .zero{{position:absolute;left:50%;top:0;height:100%;width:1px;background:#5f6966;z-index:2}} .effect-track .bar{{position:absolute;top:2px;height:9px;border-radius:5px}}
table{{border-collapse:collapse;width:100%;font-size:14px}} th,td{{padding:11px 10px;border-bottom:1px solid var(--line);vertical-align:top;text-align:left}} th{{color:var(--muted);font-weight:650}} .pill{{border-radius:999px;padding:3px 8px;font-size:12px;background:#e7eee9}} .pill.warning{{background:#fff1d9;color:#7b4a05}} .pill.error{{background:#ffe5e2;color:#8e2722}} details{{margin-top:18px}} pre{{white-space:pre-wrap;word-break:break-word;background:#202825;color:#e9f0ed;padding:18px;border-radius:10px;max-height:500px;overflow:auto}}
.notice{{border-left:4px solid var(--amber);padding:12px 16px;background:#fff5df;margin-top:20px}} @media(max-width:760px){{.hero,.grid{{grid-template-columns:1fr}}.effect-row{{grid-template-columns:58px 1fr 72px}}}}
</style>
</head>
<body><main>
<div class="eyebrow">STRIDETRIAL 0.1.0</div>
<h1>{html.escape(str(experiment.get("name", "重复实验比较")))}</h1>
<p class="muted">把成对的 StrideLIO 报告放进同一套实验设计里，检查改动有没有跨多次试验稳定出现。</p>
<section class="hero">
  <div class="card">
    <h2>本次比较</h2>
    <p><strong>{html.escape(str(experiment.get("baseline", "baseline")))}</strong> 对比 <strong>{html.escape(str(experiment.get("candidate", "candidate")))}</strong></p>
    <p>主指标 <code>{html.escape(str(experiment.get("primary_metric", "")))}</code></p>
    <p>事先声明的最小实际改善量 {threshold}{unit_suffix}</p>
    <p>纳入 {int(payload.get("included_pair_count", 0))} 组完整配对</p>
  </div>
  <div class="card verdict {verdict_class}">
    <div class="code">{html.escape(code)}</div>
    <div class="title">{html.escape(VERDICT_ZH.get(code, code))}</div>
    <p>{html.escape(str(verdict.get("summary", "")))}</p>
    <p class="muted">证据强度 {html.escape(str(verdict.get("evidence_strength", "unknown")))}</p>
  </div>
</section>
<section class="grid">
  <div class="metric"><span>基线中位数</span><strong>{_format_number(primary.get("baseline_median"))}{unit_suffix}</strong></div>
  <div class="metric"><span>候选中位数</span><strong>{_format_number(primary.get("candidate_median"))}{unit_suffix}</strong></div>
  <div class="metric"><span>中位改善量</span><strong>{_format_number(primary.get("median_improvement"))}{unit_suffix}</strong></div>
  <div class="metric"><span>改善配对占比</span><strong>{100 * float(primary.get("improved_pair_fraction", 0)):.0f}%</strong></div>
</section>
<section class="card">
  <h2>每组实验的改善量</h2>
  <p class="muted">正值在右侧，表示候选方案朝预先声明的好方向变化。图上好看不等于统计结论成立。</p>
  {_effect_chart(primary)}
</section>
<section class="card" style="margin-top:18px">
  <h2>实验设计审查</h2>
  <table><thead><tr><th>等级</th><th>问题</th><th>证据</th></tr></thead><tbody>{_audit_rows(audit.get("items", []))}</tbody></table>
</section>
<section class="card" style="margin-top:18px">
  <h2>下一轮怎么做</h2>
  <p>当前波动给出的启发式建议是总计 {int(next_experiment.get("heuristic_recommended_total_pairs", 0))} 组完整配对，还需补 {int(next_experiment.get("additional_pairs", 0))} 组。</p>
  <p class="muted">这个数字只用于实验规划，不是统计功效保证。真实结论仍需看场景一致性、顺序平衡和原始报告质量。</p>
</section>
<div class="notice">{html.escape(str(payload.get("safety_notice", "")))}</div>
<details><summary>查看完整 JSON</summary><pre>{raw_json}</pre></details>
</main></body></html>"""


def write_report(payload: JsonObject, output_dir: Path) -> tuple[Path, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "report.json"
    html_path = output_dir / "report.html"
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    html_path.write_text(render_html(payload), encoding="utf-8")
    return json_path, html_path
