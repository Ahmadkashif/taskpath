# Data sources and terms

The MIT licence covers our code only. All downloads were made on 2026-12-30.

## W3C Before and After Demonstration (in the repo, unmodified)

- **File:** `examples/w3c-bad/bad.zip`, from https://www.w3.org/WAI/demos/bad/bad.zip, offered on https://www.w3.org/WAI/demos/bad/ as "Entire Before and After Demo (BAD) as zip-archive".
- **Notice:** Copyright © 2012 W3C (MIT, ERCIM, Keio), All Rights Reserved. W3C liability, trademark, document use and software licensing rules apply.
- **Terms:** W3C Document License, https://www.w3.org/copyright/document-license-2023/. "Permission to copy, and distribute the contents of this document, or the W3C document from which this statement is linked, in any medium for any purpose and without fee or royalty is hereby granted", if copies carry a link to the original, the copyright notice and the status. "No right to create modifications or derivatives of W3C documents is granted". https://www.w3.org/WAI/about/using-wai-material/ says the same for WAI pages.
- **Our use:** the zip is not changed. `demo/index.html` and `demo/screenshot.png` show two small pictures of its pages, with the notice above.

## W3C ACT Rules test cases (not in the repo)

- **Source:** https://www.w3.org/WAI/content-assets/wcag-act-rules/testcases.json, rules 80af7b and oj04fd, 25 cases. `scripts/fetch.py` downloads them into `data/`, which git ignores.
- **Terms:** W3C Software and Document Notice and License, https://act-rules.github.io/pages/license/: "Permission to copy, modify, and distribute this work, with or without modification, for any purpose and without fee or royalty is hereby granted", with the notice included.
- **In the repo:** case names, links, expected results and our scores, in `study/results.json`.

## axe-core 4.14.1 (not in the repo)

- **Source:** https://registry.npmjs.org/axe-core/-/axe-core-4.14.1.tgz, licence MPL-2.0.
- **Our use:** run as a baseline in the study only. It is not a dependency and no copy is shipped. Its rule names and counts are in `study/results.json`.
