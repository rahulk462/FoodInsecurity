#!/usr/bin/env bash
# Build the paper: Markdown -> HTML (pandoc, MathML) -> PDF (headless Chromium via Playwright for Node).
set -euo pipefail
cd "$(dirname "$0")"
pandoc paper.md -s --mathml --css paper.css --embed-resources -o paper.html
node -e "
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const p = await b.newPage();
  await p.goto('file://' + process.argv[1], { waitUntil: 'networkidle' });
  await p.pdf({ path: process.argv[2], format: 'Letter', printBackground: true, preferCSSPageSize: true,
                displayHeaderFooter: true, headerTemplate: '<span></span>',
                footerTemplate: '<div style=\"font-size:8px;width:100%;text-align:center;color:#777\"><span class=\"pageNumber\"></span></div>' });
  await b.close();
})();" "$PWD/paper.html" "$PWD/resilient_roots_paper.pdf"
echo "wrote $PWD/resilient_roots_paper.pdf"
