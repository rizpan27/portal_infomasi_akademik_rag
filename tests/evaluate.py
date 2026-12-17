import sys
import json
import time
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.append(str(ROOT_DIR / "src"))

from rag_engine import AcademicRAGEngine

DATASET_PATH = ROOT_DIR / "tests" / "test_dataset.json"
REPORT_PATH = ROOT_DIR / "tests" / "evaluation_report.json"

# Tarif referensi API LLM ringan (USD per 1 juta token) untuk simulasi FinOps
PRICE_PER_1M_INPUT_USD = 0.075
PRICE_PER_1M_OUTPUT_USD = 0.30
USD_TO_IDR = 16000


def main():
    if not DATASET_PATH.exists():
        print(f"[ERROR] File dataset tidak ditemukan di {DATASET_PATH}")
        return

    with open(DATASET_PATH, "r", encoding="utf-8") as f:
        test_cases = json.load(f)

    print("[INIT] Memuat AcademicRAGEngine & mereset cache agar pengujian bersih...")
    engine = AcademicRAGEngine()
    engine.clear_semantic_cache()

    results = []
    total_latency = 0.0
    total_input_tokens = 0
    total_output_tokens = 0
    passed_routing_checks = 0
    cache_hit_latencies = []

    print(f"\n=== MENJALANKAN {len(test_cases)} SKENARIO PENGUJIAN ===\n")

    for tc in test_cases:
        scope = tc.get("scope_filter", "Semua Cakupan")
        print(f"[{tc['id']}] ({tc['category']}) [Scope: {scope}]")
        print(f"   Q: {tc['query']}")

        res = engine.ask(query=tc["query"], top_k=5, scope_filter=scope)

        routing_ok = (res["is_escalated"] == tc["expect_escalation"])
        if routing_ok:
            passed_routing_checks += 1

        is_hit = res.get("is_cache_hit", False)
        if is_hit:
            cache_hit_latencies.append(res["latency_sec"])

        total_latency += res["latency_sec"]
        total_input_tokens += res["input_tokens"]
        total_output_tokens += res["output_tokens"]

        cited_docs = list({
            f"{s['source_document']} [{s['campus_scope']}] ({s['article']})"
            for s in res["sources"]
        })

        print(f"   Routing: {'PASS' if routing_ok else 'FAIL'} | Cache Hit: {is_hit} | Latensi: {res['latency_sec']}s")
        print(f"   Token (In/Out): {res['input_tokens']} / {res['output_tokens']}")
        print(f"   Sitasi: {', '.join(cited_docs) if cited_docs else 'Tidak ada (Eskalasi/Kosong)'}\n")

        results.append({
            "id": tc["id"],
            "category": tc["category"],
            "scope_filter": scope,
            "query": tc["query"],
            "expected_behavior": tc["expected_behavior"],
            "routing_passed": routing_ok,
            "is_escalated": res["is_escalated"],
            "is_cache_hit": is_hit,
            "latency_sec": res["latency_sec"],
            "input_tokens": res["input_tokens"],
            "output_tokens": res["output_tokens"],
            "cited_sources": cited_docs,
            "full_answer": res["answer"]
        })

        time.sleep(1)

    num_cases = len(test_cases)
    avg_latency = round(total_latency / num_cases, 3)
    avg_in_tokens = round(total_input_tokens / num_cases, 1)
    avg_out_tokens = round(total_output_tokens / num_cases, 1)
    cache_hit_avg_latency = (
        round(sum(cache_hit_latencies) / len(cache_hit_latencies), 3)
        if cache_hit_latencies else 0.0
    )

    # Simulasi FinOps: 200 pertanyaan/hari x 30 hari = 6.000 kueri/bulan
    monthly_queries = 200 * 30
    est_monthly_in_tokens = avg_in_tokens * monthly_queries
    est_monthly_out_tokens = avg_out_tokens * monthly_queries
    est_monthly_cost_usd = (
        (est_monthly_in_tokens / 1_000_000) * PRICE_PER_1M_INPUT_USD
        + (est_monthly_out_tokens / 1_000_000) * PRICE_PER_1M_OUTPUT_USD
    )
    est_monthly_cost_idr = round(est_monthly_cost_usd * USD_TO_IDR, 0)

    summary = {
        "total_test_cases": num_cases,
        "routing_accuracy_percent": round((passed_routing_checks / num_cases) * 100, 1),
        "cache_hit_count": len(cache_hit_latencies),
        "cache_hit_avg_latency_sec": cache_hit_avg_latency,
        "average_latency_sec": avg_latency,
        "average_input_tokens_per_query": avg_in_tokens,
        "average_output_tokens_per_query": avg_out_tokens,
        "finops_simulation_6000_queries_per_month": {
            "estimated_monthly_cost_usd": round(est_monthly_cost_usd, 4),
            "estimated_monthly_cost_idr": est_monthly_cost_idr,
            "infrastructure_hosting_note": "Qdrant & Streamlit berjalan lokal via Docker (Rp 0 biaya cloud vector DB)"
        },
        "detailed_results": results
    }

    with open(REPORT_PATH, "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)

    print("=== RINGKASAN EVALUASI & FINOPS ===")
    print(f"Akurasi Routing Tier-1/Tier-2 : {summary['routing_accuracy_percent']}% ({passed_routing_checks}/{num_cases})")
    print(f"Semantic Cache Hit            : {summary['cache_hit_count']} kueri (Rata-rata latensi: {cache_hit_avg_latency}s)")
    print(f"Rata-rata Latensi Keseluruhan : {avg_latency} detik")
    print(f"Rata-rata Token per Kueri     : {avg_in_tokens} input / {avg_out_tokens} output")
    print(f"Estimasi Biaya 6.000 Kueri/Bln: ${round(est_monthly_cost_usd, 2)} (~Rp {est_monthly_cost_idr:,.0f})")
    print(f"\n[OK] Laporan lengkap disimpan di: {REPORT_PATH}")


if __name__ == "__main__":
    main()