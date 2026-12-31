# The Kubernetes Codex

**From your first Pod to operating at scale** · First edition · Kubernetes v1.36

## Start reading

| Device | File | How to open it |
| --- | --- | --- |
| iPhone or iPad | [EPUB](The-Kubernetes-Codex.epub) | Transfer the file with iCloud Drive or AirDrop. In Files, choose Share and select Books. Adjust the text size in Books. |
| Mac | [EPUB](The-Kubernetes-Codex.epub) | Open with Books. Use the contents to jump to a chapter. |
| Windows, Mac or Linux | [Offline reader](docs/index.html) | Download the HTML file and open it in a browser. Filter the contents by topic or search the full text with Ctrl+F or Command+F. |
| Print or fixed pages | [PDF](The-Kubernetes-Codex.pdf) | Open the bookmarks panel to move by chapter and section. |

The files work locally. External references need a network connection. No server, account or cluster is needed to read. GitHub may display HTML as source, so open the downloaded file locally.

## Learn by doing

1. Read Chapters 1–4. Draw the path from a desired replica count to a running process.
2. Follow Chapter 5 using the two supplied [lab files](lab/). Start in a new local directory and copy only the two YAML files into it. Keep your isolated cluster configuration outside this repository. The lab needs Docker, kind and kubectl. Bash examples work in a suitable WSL or macOS terminal.
3. Break readiness in Chapter 6 and the Service selector in Chapter 13, one at a time. Predict the symptoms, observe them, restore the original file and verify an HTTP response.
4. Use Chapters 30–33 for incident practice. Cover the diagnosis, write your first three checks, then compare.
5. Work through the 30/60/90-day plan in Chapter 34 and defend your Appendix A capacity and recovery decisions to another engineer.

Tidewater is a fictional shop. Only the small checkout stand-in is bundled. The remaining architecture, commands, sample outputs and incidents are teaching material. Use an isolated environment for experiments. Some topics require additional controllers, a policy-capable network or managed cloud services. Check the documentation for your deployed versions before adapting an example.

## Source and builds

The manuscript lives under `book/chapters/`. Reading order and metadata live in `book/spec/book.json`. The browser and print styles are in `book/shell/`. Editing the generated HTML directly will lose your changes on the next build.

For rebuilding, use Python 3.12 with PyYAML and lxml, Node.js with a built-in WebSocket client (tested with Node 26), and a local Edge or Chromium browser. Set `CODEX_BROWSER` to the browser executable if autodetection fails. The reader needs none of these build tools.

```sh
cd book
python tools/check.py all
python tools/release.py
python tools/verify.py
```

The release command writes the EPUB and PDF at the repository root and the HTML reader in `docs/`. Browser profiles, temporary art and build intermediates stay under ignored folders. After editing Chapter 5, keep the lab files aligned with the code samples. For publication, validate the EPUB with EPUBCheck and inspect the rendered PDF and mobile layout.
