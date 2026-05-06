"""
ExportConnect — RAG Retrieval Evaluation.
Calculates Recall@K and MRR using Ground Truth queries.

Ground Truth is defined as (Query, [Expected Chunk IDs]).
"""

import json
import time
from typing import List, Optional
from dataclasses import dataclass, asdict

import structlog
from modules.catalogue.services.rag.vector_client import retrieve_context

logger = structlog.get_logger(__name__)

@dataclass
class EvalQuery:
    query: str
    expected_chunk_ids: List[str]
    filter_market: Optional[str] = None
    filter_category: Optional[str] = None
    section_name: Optional[str] = None

# ── Ground Truth Suite ────────────────────────────────────────────────────
EVAL_SUITE = [
    EvalQuery(
        query="Codex STAN 1-1985 labelling requirements",
        expected_chunk_ids=["codex_stan_1_1985_01"],
        filter_category="codex"
    ),
    EvalQuery(
        query="Incoterms FOB responsibilities and risk transfer",
        expected_chunk_ids=["incoterms_fob"],
        filter_category="incoterms"
    ),
    EvalQuery(
        query="EU Green Claims Directive anti-greenwashing rules",
        expected_chunk_ids=["anti_greenwashing_guide"],
        filter_category="esg"
    ),
    EvalQuery(
        query="Algerian olive oil export customs duties",
        expected_chunk_ids=[], # PLACEHOLDER
        filter_market="algeria"
    ),
    EvalQuery(
        query="Gulf market Halal certification requirements",
        expected_chunk_ids=[], # PLACEHOLDER
        filter_market="gulf"
    )
]

def run_evaluation(k_values=[1, 3, 5]):
    """
    Runs the evaluation suite and calculates retrieval metrics.
    """
    results = []
    
    # Aggregated metrics
    total_queries = 0
    recalls = {k: 0 for k in k_values}
    mrr_sum = 0
    
    print("\n" + "="*60)
    print("RAG RETRIEVAL EVALUATION RUNNER")
    print("="*60)
    
    for eval_q in EVAL_SUITE:
        if not eval_q.expected_chunk_ids:
            print(f"[-] Skipping placeholder query: '{eval_q.query}'")
            continue
            
        total_queries += 1
        t0 = time.perf_counter()
        
        # Run retrieval
        response = retrieve_context(
            query=eval_q.query,
            n_results=max(k_values),
            filter_market=eval_q.filter_market,
            filter_category=eval_q.filter_category,
            section_name=eval_q.section_name
        )
        
        duration = time.perf_counter() - t0
        retrieved_ids = [c["metadata"].get("chunk_id") for c in response["chunks"]]
        
        # Calculate metrics for this query
        hit_at_k = {k: False for k in k_values}
        reciprocal_rank = 0
        
        for rank, rid in enumerate(retrieved_ids, 1):
            if rid in eval_q.expected_chunk_ids:
                if reciprocal_rank == 0:
                    reciprocal_rank = 1 / rank
                
                for k in k_values:
                    if rank <= k:
                        hit_at_k[k] = True
        
        # Update aggregates
        for k in k_values:
            if hit_at_k[k]:
                recalls[k] += 1
        mrr_sum += reciprocal_rank
        
        # Record result
        res = {
            "query": eval_q.query,
            "expected_ids": eval_q.expected_chunk_ids,
            "retrieved_ids": retrieved_ids,
            "hits": hit_at_k,
            "reciprocal_rank": round(reciprocal_rank, 3),
            "duration_ms": round(duration * 1000, 2)
        }
        results.append(res)
        
        status = "PASSED" if hit_at_k[1] else "DEGRADED" if hit_at_k[5] else "FAILED"
        print(f"[{status}] Query: '{eval_q.query}'")
        print(f"         MRR: {round(reciprocal_rank, 3)} | Top Result: {retrieved_ids[0] if retrieved_ids else 'None'}")

    # Final Aggregation
    final_metrics = {
        "mrr": round(mrr_sum / total_queries, 3) if total_queries > 0 else 0,
        "recalls": {f"recall@{k}": round(recalls[k] / total_queries, 3) if total_queries > 0 else 0 for k in k_values},
        "total_queries_tested": total_queries
    }
    
    print("-" * 60)
    print("FINAL EVALUATION METRICS")
    print(f"Total Queries: {total_queries}")
    print(f"MRR:           {final_metrics['mrr']}")
    for k, val in final_metrics["recalls"].items():
        print(f"{k.upper():12s}: {val}")
    print("=" * 60 + "\n")
    
    # Save report
    report = {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "metrics": final_metrics,
        "detail": results
    }
    
    with open("logs/rag_evaluation.json", "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    
    return report

if __name__ == "__main__":
    run_evaluation()
