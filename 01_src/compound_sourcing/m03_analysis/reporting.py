"""03d — Generate final HTML / Excel reports."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

import pandas as pd

logger = logging.getLogger(__name__)


class Reporting:
    """Build campaign-level HTML and Excel reports."""

    def __init__(self, config: Dict[str, Any]):
        self.config = config

    def build_reports(
        self,
        ranked_analogs: pd.DataFrame,
        clusters: pd.DataFrame,
        vendors: pd.DataFrame,
        output_dir: Path,
        campaign_config: Dict[str, Any],
    ) -> List[Path]:
        output_dir.mkdir(parents=True, exist_ok=True)
        formats = [f.lower() for f in (self.config.get("formats") or ["html"])]
        top_n = int(self.config.get("content", {}).get("top_n", 100))

        top = ranked_analogs.head(top_n) if ranked_analogs is not None else pd.DataFrame()

        written: List[Path] = []
        if "html" in formats:
            written.append(self._write_html(top, clusters, vendors, output_dir, campaign_config))
        if "excel" in formats or "xlsx" in formats:
            written.append(self._write_excel(top, clusters, vendors, output_dir))
        return written

    def _write_html(
        self,
        top: pd.DataFrame,
        clusters: pd.DataFrame,
        vendors: pd.DataFrame,
        output_dir: Path,
        campaign_config: Dict[str, Any],
    ) -> Path:
        try:
            from jinja2 import Template
        except ImportError:
            logger.warning("Jinja2 not installed; falling back to inline HTML")
            return self._write_html_plain(top, output_dir, campaign_config)

        template = Template(_HTML_TEMPLATE)
        html = template.render(
            campaign_id=campaign_config.get("campaign_id", "?"),
            generated_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            n_analogs=len(top),
            n_clusters=int(clusters["cluster_id"].nunique()) if (clusters is not None and not clusters.empty) else 0,
            n_with_vendors=int((vendors["n_vendors"] > 0).sum()) if (vendors is not None and not vendors.empty and "n_vendors" in vendors.columns) else 0,
            top_table=top.to_html(index=False, classes="rt", border=0, na_rep="—"),
            cluster_summary=_cluster_summary_html(clusters),
            vendor_summary=_vendor_summary_html(vendors),
        )
        out = output_dir / "analog_discovery_report.html"
        out.write_text(html, encoding="utf-8")
        return out

    def _write_html_plain(
        self, top: pd.DataFrame, output_dir: Path, campaign_config: Dict[str, Any]
    ) -> Path:
        out = output_dir / "analog_discovery_report.html"
        body = top.to_html(index=False, na_rep="—") if not top.empty else "<p>No analogs.</p>"
        out.write_text(
            f"<html><body><h1>{campaign_config.get('campaign_id','?')}</h1>{body}</body></html>",
            encoding="utf-8",
        )
        return out

    def _write_excel(
        self,
        top: pd.DataFrame,
        clusters: pd.DataFrame,
        vendors: pd.DataFrame,
        output_dir: Path,
    ) -> Path:
        out = output_dir / "purchase_priority_list.xlsx"
        try:
            with pd.ExcelWriter(out, engine="openpyxl") as writer:
                (top if top is not None else pd.DataFrame()).to_excel(
                    writer, sheet_name="ranked_analogs", index=False
                )
                if clusters is not None and not clusters.empty:
                    clusters.to_excel(writer, sheet_name="clusters", index=False)
                if vendors is not None and not vendors.empty:
                    vendors.to_excel(writer, sheet_name="vendors", index=False)
        except ImportError:
            logger.warning("openpyxl not installed; writing CSV instead of XLSX")
            top.to_csv(out.with_suffix(".csv"), index=False)
            return out.with_suffix(".csv")
        return out


def _cluster_summary_html(clusters: pd.DataFrame) -> str:
    if clusters is None or clusters.empty:
        return "<p><em>No clusters computed.</em></p>"
    summary = (
        clusters.groupby("cluster_id")
        .agg(size=("analog_id", "size"), centroid=("is_centroid", "any"))
        .reset_index()
        .sort_values("size", ascending=False)
        .head(50)
    )
    return summary.to_html(index=False, classes="rt", border=0)


def _vendor_summary_html(vendors: pd.DataFrame) -> str:
    if vendors is None or vendors.empty:
        return "<p><em>No vendor data.</em></p>"
    cols = [c for c in ["best_vendor", "n_vendors", "best_price_usd"] if c in vendors.columns]
    if not cols:
        return "<p><em>No vendor data.</em></p>"
    by_vendor = vendors.groupby("best_vendor").size().rename("n_analogs").reset_index()
    return by_vendor.to_html(index=False, classes="rt", border=0)


_HTML_TEMPLATE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<title>Analog discovery — {{ campaign_id }}</title>
<style>
  body{font-family:system-ui,sans-serif;margin:24px;color:#222;}
  h1{margin-bottom:0;} h2{margin-top:32px;}
  .meta{color:#666;font-size:0.9em;margin-bottom:16px;}
  .stats{display:flex;gap:24px;margin:16px 0;}
  .stat{padding:12px 16px;background:#f4f6fa;border-radius:6px;}
  .stat strong{display:block;font-size:1.4em;}
  table.rt{border-collapse:collapse;font-size:0.9em;}
  table.rt th,table.rt td{padding:4px 10px;border-bottom:1px solid #eee;}
  table.rt th{text-align:left;background:#fafbfc;}
</style></head>
<body>
<h1>Analog discovery report</h1>
<div class="meta">Campaign <code>{{ campaign_id }}</code> · generated {{ generated_at }}</div>
<div class="stats">
  <div class="stat"><strong>{{ n_analogs }}</strong>top-ranked analogs</div>
  <div class="stat"><strong>{{ n_clusters }}</strong>clusters</div>
  <div class="stat"><strong>{{ n_with_vendors }}</strong>with at least one vendor</div>
</div>
<h2>Top analogs</h2>
{{ top_table | safe }}
<h2>Cluster summary</h2>
{{ cluster_summary | safe }}
<h2>Vendor summary</h2>
{{ vendor_summary | safe }}
</body></html>
"""
