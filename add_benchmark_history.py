from pathlib import Path

p = Path("latency_benchmark.py")
s = p.read_text()

if "latency_history.jsonl" in s:
    print("Geçmiş kayıt sistemi zaten eklenmiş.")
    raise SystemExit(0)

if "results = []" not in s:
    raise SystemExit("'results = []' bulunamadı. Dosya değiştirilmedi.")

if 'Path("data/latency_benchmark.json").write_text(' not in s:
    raise SystemExit("Benchmark kayıt bölümü bulunamadı. Dosya değiştirilmedi.")

if "from datetime import datetime, timezone" not in s:
    s = "from datetime import datetime, timezone\n" + s

s = s.replace(
    "results = []",
    'scan_time = datetime.now(timezone.utc).isoformat()\nresults = []',
    1
)

marker = '    result = {\n        "netuid": miner["netuid"],'
if marker not in s:
    raise SystemExit("Miner sonuç sözlüğü bulunamadı. Dosya değiştirilmedi.")

s = s.replace(
    marker,
    '    result = {\n        "measured_at": scan_time,\n        "netuid": miner["netuid"],',
    1
)

save_marker = 'print("\\nSaved: data/latency_benchmark.json")'
history_code = '''
history_path = Path("data/latency_history.jsonl")
with history_path.open("a", encoding="utf-8") as history_file:
    for item in results:
        history_file.write(json.dumps(item, ensure_ascii=False) + "\\\\n")

print(f"History appended: {len(results)} records")
'''

if save_marker not in s:
    raise SystemExit("Kayıt sonrası işaret bulunamadı. Dosya değiştirilmedi.")

s = s.replace(save_marker, history_code + "\n" + save_marker, 1)

p.write_text(s)
print("Benchmark geçmiş sistemi eklendi.")
