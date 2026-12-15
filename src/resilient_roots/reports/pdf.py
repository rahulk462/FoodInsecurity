"""Render county report HTML to PDF with headless Chromium (Playwright for Node).

    python -m resilient_roots.reports.pdf 34033 19153     # writes <fips>.pdf next to the HTML
Needs Node with the `playwright` package and a Chromium build (both present in the
project's cloud environment).
"""
from __future__ import annotations

import json
import subprocess
import sys

from resilient_roots.config import load_crop

JS = r"""
const { chromium } = require('playwright');
(async () => {
  const jobs = JSON.parse(process.argv[1]);
  const browser = await chromium.launch();
  const page = await browser.newPage();
  for (const [src, dst] of jobs) {
    await page.goto('file://' + src);
    await page.pdf({ path: dst, format: 'Letter', printBackground: true, margin: {top:'14mm',bottom:'14mm',left:'14mm',right:'14mm'} });
  }
  await browser.close();
})();
"""


def to_pdf(fips: list[str], crop_key: str = "corn") -> list[str]:
    d = load_crop(crop_key).processed_dir / "reports"
    jobs = [[str(d / f"{f}.html"), str(d / f"{f}.pdf")] for f in fips if (d / f"{f}.html").exists()]
    if jobs:
        subprocess.run(["node", "-e", JS, json.dumps(jobs)], check=True)
    return [j[1] for j in jobs]


if __name__ == "__main__":
    print("\n".join(to_pdf(sys.argv[1:])))
