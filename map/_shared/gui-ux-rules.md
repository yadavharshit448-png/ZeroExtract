# Desktop GUI & UX Invariants (Gamers & Non-Tech Users)

Apply whenever editing `zeroextract/cli/gui.py`:

1. **Plain-Language Copy (Zero Jargon by Default)**:
   - Never expose raw CLI flags or internal terms (`EOCD-less ZIP`, `--recover`, `0-Byte Preflight`, `sidecar journal`) as primary labels.
   - Use plain-English equivalents (*"Verify files before extracting"*, *"Fix damaged ZIP"*, *"Test without changing files"*), tucking technical details into tooltips or the **Advanced** expander.
2. **Unmistakable In-Place Warning**:
   - Warn users clearly *before* extraction begins that original archive parts are freed as files extract so they keep a backup if needed.
3. **Hero Drop Zone on Launch**:
   - Never show an empty white table at startup. Show the centered drop zone (*"Drop .zip, .rar, or .7z here..."*) with `QDragEnterEvent` / `QDropEvent` and an obvious **Open archive** button.
4. **Actionable Completion & Gamer Feedback**:
   - Offer an **Open output folder** button directly on completion.
   - Keep **Free Space**, **Space Saved**, and **ETA** visible throughout multi-part extractions.
