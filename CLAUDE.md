## graphify

This project has a knowledge graph at graphify-out/ with god nodes, community structure, and cross-file relationships.

Rules:
- graphify-out/ bu depoda saklanmaz (herkese açık depo; kodun haritası yayımlanmasın). Yoksa önce oluştur: `pip install --break-system-packages graphifyy && graphify update .` (yerel, ~10 sn, dışarı veri göndermez).
- When graphify-out/graph.json exists, run `graphify query "<question>"` before your first grep, search or source-file read for a codebase question, and put this rule in every subagent prompt that explores code. Read raw files only for lines the graph or an earlier read already located. Use `graphify path "<A>" "<B>"` for relationships and `graphify explain "<concept>"` for focused concepts. When the answer is under a Markdown heading, `graphify section "<heading>"` prints that section's text, so the .md need not be opened. These return a scoped subgraph, usually much smaller than GRAPH_REPORT.md or raw grep output.
- If graphify-out/wiki/index.md exists, use it for broad navigation instead of raw source browsing.
- Read graphify-out/GRAPH_REPORT.md only for broad architecture review or when query/path/explain do not surface enough context.
- After modifying code, run `graphify update .` to keep the graph current (AST-only, no API cost).
- A committed graphify-out/graph.json is rewritten whole on every build, so a large diff to it in a pull request is expected. Do not flag it as churn or suggest skipping the graph rebuild or its hooks.


## Çalışma araçları (Mustafa'nın projelerinde ortak)
- **Belgeler (PDF, Word, Excel, PowerPoint, görsel):** önce Microsoft MarkItDown ile Markdown'a çevir, sonra oku — `pip install --break-system-packages "markitdown[all]"`, `markitdown dosya.pdf > /tmp/claude-0/dosya.md`. Yerel çalışır; görsel açıklama / Azure seçenekleri buluta veri gönderir, kullanma.
- **Kod:** yukarıdaki Graphify kuralı (önce `graphify query/explain/path`).
- **Büyük, çok adımlı iş — danışman stratejisi:** ana oturum (Opus) planlar, karar verir, denetler, test eder ve yayınlar; iyi tarif edilmiş mekanik parçalar Sonnet/Haiku alt ajanlarına verilir (yasak: push, yayın, silme, kişisel veriyi açığa çıkarma). Küçük işte alt ajan kullanma. Büyük değişiklikten sonra bağımsız Fable denetimi.
