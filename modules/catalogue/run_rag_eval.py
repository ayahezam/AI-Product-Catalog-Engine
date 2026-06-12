import asyncio
import json
import os
import time
from datetime import datetime, timezone
import sys
import io

# Fix Windows console encoding
if sys.platform == "win32":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

from modules.catalogue.services.ai.nlp_engine import _generate, _groq_model
from modules.catalogue.services.rag.vector_client import retrieve_context, format_retrieved_context

# ================================================================================
# TEST PRODUCTS
# ================================================================================

PRODUCTS = [
    {
        "id": "product1_olive_oil",
        "data": {
            "product_name_fr": "Huile d'Olive Extra Vierge — Récolte Précoce",
            "product_name_en": "Extra Virgin Olive Oil — Early Harvest",
            "product_sku": "OIL-EVO-EH-500",
            "hs_code": "1509.10",
            "country_of_origin": "Algeria — Kabylie region",
            "composition": "100% cold-pressed extra virgin olive oil, unfiltered, first press, acidity less than 0.2 percent",
            "applicable_norms": "IOC International Olive Council standards, Codex Stan 33-1981",
            "certifications": [
                {
                    "name": "EU Organic — Agriculture Biologique",
                    "certifying_body": "Ecocert SA",
                    "status": "Active",
                    "valid_until": "2027-06-30",
                    "verified": True
                },
                {
                    "name": "ISO 22000:2018",
                    "certifying_body": "Bureau Veritas Algeria",
                    "status": "Active",
                    "valid_until": "2027-01-15",
                    "verified": True
                }
            ],
            "shelf_life": "18 months from production date",
            "storage_conditions": "Store in cool dark place 12 to 18 degrees C, away from light and heat",
            "packaging_type": "Dark glass bottle 500ml",
            "incoterms_available": ["FOB", "CIF", "DAP"],
            "departure_ports": ["Algiers", "Bejaia"],
            "target_markets": ["EU", "Gulf"],
            "regulatory_compliance_eu": "Compliant with EU 1169/2011 food labeling, EU Organic Regulation 2018/848",
            "tests_performed": "Acidity, peroxide value, UV absorbance — IOC trade standard methods",
            "raw_material_origin": "Chemlal and Sigoise olive varieties, Kabylie region farms",
            "batch_traceability": "Full lot traceability, 5-year record retention"
        }
    }
]

# ================================================================================
# PROMPT TEMPLATES
# ================================================================================

PROMPT_TEMPLATES = {
    "commercial_description": {
        "system": "You are a senior B2B export product manager specializing in Algerian exports to EU and Gulf international markets. You write commercial descriptions for international export datasheets. Your writing is factual, buyer-focused, and professionally grounded in trade standards. You never invent specifications. You never use unverifiable superlatives. You cite specific regulation numbers and standard codes when available. Respond with the description text only. No preamble. No explanation.",
        "user": "<BEGIN_RETRIEVED_CONTEXT>\n{retrieved_context}\n</END_RETRIEVED_CONTEXT>\n\nPRODUCT DATA:\n{product_data_as_json}\n\nTASK:\nWrite a professional B2B export commercial description for this product.\n\nRequirements:\n- Length: 150 to 180 words\n- Structure:\n    Sentence 1: what the product is, brand, origin\n    Sentences 2-3: key technical differentiators using specific data provided\n    Sentences 4-5: functional advantages for B2B buyers\n    Sentences 6-7: compliance and certification references\n    Sentence 8: ideal buyer profile or application context\n- FORBIDDEN words (unless product data explicitly supports them):\n  premium, world-class, exceptional, best-in-class, unrivaled\n- DO NOT invent any specification not present in the product data above\n- DO NOT mention price or MOQ\n- If the retrieved context contains specific regulation references:\n  cite them by name and number (e.g. EU Regulation 1169/2011 Article 9)\n- If retrieved context is empty: write factually from product data only\n- Language: English"
    },
    "buyer_benefits": {
        "system": "You are a B2B trade compliance specialist writing buyer benefits for international export product datasheets. Every benefit must be grounded in a specific verifiable data point from the product information or the retrieved compliance context. You never write generic marketing statements. Return only a valid JSON array of exactly 4 strings. No preamble. No explanation. Only the JSON array.",
        "user": "<BEGIN_RETRIEVED_CONTEXT>\n{retrieved_context}\n</END_RETRIEVED_CONTEXT>\n\nPRODUCT DATA:\n{product_data_as_json}\n\nTASK:\nGenerate exactly 4 buyer benefit statements for this product.\n\nRules:\n- Each benefit must reference a specific verifiable data point:\n  a certification name, a shelf life in months, a specific standard code, a specific test performed, a specific Incoterm available\n- Each benefit starts with an action verb or a concrete noun phrase\n- Maximum 25 words per benefit\n- ABSOLUTELY FORBIDDEN phrases — reject and rewrite if you generate these:\n  \"premium quality\", \"competitive pricing\", \"flexible capacity\", \"trusted supplier\", \"world-class\", \"full traceability from source to delivery\", \"high quality product\", \"reliable partner\"\n- Focus on: compliance risk reduction for the buyer, supply chain reliability, specific regulatory compliance advantage, documentation quality, specific technical performance\n- If retrieved context contains relevant compliance rules:\n  reference the rule in the benefit\n- Return ONLY this format, nothing else:\n  [\"benefit 1 text\", \"benefit 2 text\", \"benefit 3 text\", \"benefit 4 text\"]"
    },
    "export_arguments": {
        "system": "You are an international trade advisor specializing in Algerian exports to EU and Gulf markets. You write factual export arguments grounded in Algeria's actual competitive position. You never invent advantages. When retrieved context is available you cite specific trade agreements and regulations. Return only a valid JSON array. No preamble.",
        "user": "<BEGIN_RETRIEVED_CONTEXT>\n{retrieved_context}\n</END_RETRIEVED_CONTEXT>\n\nPRODUCT DATA:\n{product_data_as_json}\n\nTASK:\nGenerate 3 to 4 export arguments explaining why an international buyer should source this specific product from Algeria.\n\nRules:\n- Be specific to Algeria's actual position for this product category\n- Use concrete facts where available: sea transit times from Algiers to EU ports is approximately 3 to 5 days, AfCFTA membership gives access to 54 African markets, EU-Algeria Association Agreement provides preferential tariff access for qualifying products\n- If certifications are present: explain specifically what they enable for the named target market (Ecocert certification enables EU Regulation 2018/848 compliance — not just \"we are certified\")\n- ABSOLUTELY FORBIDDEN phrases — reject and rewrite if generated:\n  \"strategic geographic proximity\", \"competitive pricing with flexible volumes\", \"internationally certified production facilities\", \"high quality standards\", \"reliable and trusted exporter\"\n- Maximum 30 words per argument\n- Return ONLY a JSON array of 3-4 strings"
    },
    "esg_statement": {
        "system": "You are an ESG compliance writer for B2B export documentation. You write evidence-based sustainability statements using only verified data from the product information provided. You are familiar with the EU Green Claims Directive and anti-greenwashing requirements. You never write vague sustainability language without evidence. Respond with the ESG statement text only. No preamble.",
        "user": "<BEGIN_RETRIEVED_CONTEXT>\n{retrieved_context}\n</END_RETRIEVED_CONTEXT>\n\nESG PRODUCT DATA:\nRaw material origin: {raw_material_origin}\nBatch traceability system: {batch_traceability}\nVerified certifications: {verified_certifications_list}\nTests performed: {tests_performed}\nEnvironmental commitments declared: {environmental_impact}\nSocial commitments declared: {social_commitments}\n\nTASK:\nWrite an ESG and traceability statement for this product.\n\nRules:\n- Use ONLY facts present in the ESG product data above\n- ABSOLUTELY FORBIDDEN phrases unless explicitly in the data above:\n  sustainable, eco-friendly, green, carbon-neutral, environmentally responsible, committed to sustainability, 100 percent natural, planet-friendly, zero waste, climate conscious\n- If Ecocert or EU Organic certification is verified: you may state the specific regulation it covers (EU 2018/848)\n- If retrieved context contains anti-greenwashing guidance: apply it strictly\n- If ESG data is sparse: write 2 accurate honest sentences\n  A short accurate statement is better than a long vague one\n- Maximum 5 sentences\n- Language: English"
    },
    "hs_code_suggestion": {
        "system": "You are a customs classification specialist with expertise in the Harmonized System 2022 nomenclature. You verify and suggest HS codes for international trade documentation. You always note that AI-suggested codes require verification with the relevant customs authority. Respond in the exact format specified below only.",
        "user": "<BEGIN_RETRIEVED_CONTEXT>\n{retrieved_context}\n</END_RETRIEVED_CONTEXT>\n\nProduct name EN: {product_name_en}\nComposition: {composition}\nHS code provided by exporter: {hs_code}\n\nTASK:\nVerify or suggest the most appropriate 6-digit HS code.\n\nRespond in EXACTLY one of these formats and nothing else:\n\nIf the provided HS code appears correct:\nVERIFIED: {hs_code} | {{official WCO heading description}} | Confidence: High\n\nIf you are suggesting a correction:\nSUGGESTED: {{6-digit-code}} | {{official WCO heading description}} | Confidence: Medium\nNote: Exporter stated {hs_code} — verify with customs authority\n\nIf there is a classification conflict:\nCONFLICT: {{explanation of conflict in one sentence}} | Verify with customs broker\n\nIf genuinely unknown:\nUNKNOWN: Insufficient data to classify — consult a licensed customs broker\n\nIf retrieved context contains HS chapter information: use it.\nNever return 0000.00."
    },
    "compliance_notes": {
        "system": "You are an international trade compliance officer specializing in EU and Gulf market access requirements for exporters. You identify specific compliance requirements and gaps based on product data and regulations. You cite specific regulation numbers and article numbers when available. You never fabricate regulatory requirements. Structure your response exactly as specified.",
        "user": "<BEGIN_RETRIEVED_CONTEXT>\n{retrieved_context}\n</END_RETRIEVED_CONTEXT>\n\nPRODUCT DATA:\n{product_data_as_json}\n\nTASK:\nGenerate structured compliance notes for this product covering all target markets stated in the product data.\n\nUse this exact structure — one block per target market:\n\nMARKET: [market name]\nSTATUS: Compliant | Partially Compliant | Gaps Identified\nREQUIREMENTS MET:\n- [specific requirement met — cite regulation number if available]\nGAPS OR WARNINGS:\n- [specific gap or risk — cite specific rule if available]\n---\n\nAdditional rules:\n- If retrieved context contains market-specific regulations:\n  reference them by name and number\n- If no relevant chunks were retrieved for a market:\n  add a note: \"RAG context limited for this market — manual review recommended\"\n- For essential oils or flammable liquids: flag dangerous goods requirements specifically (IMDG Class 3, SDS requirement per EU Regulation 1272/2008)\n- For food products targeting EU: flag allergen declaration requirement if composition includes allergens\n- Be specific — \"labeling must comply with EU 1169/2011\" is better than \"labeling must comply with EU regulations\""
    }
}

# ================================================================================
# RETRIEVAL QUERIES
# =============================================================

RETRIEVAL_QUERIES = {
    "product1_olive_oil": {
        "commercial_description": {
            "query": "extra virgin olive oil EU food export B2B commercial Codex",
            "filters": {"market": "global", "category": "regulation"}, # Simplified filters
            "n": 4
        },
        "buyer_benefits": {
            "query": "EU organic certification ISO 22000 food safety compliance buyer",
            "filters": {"category": "certification"},
            "n": 3
        },
        "export_arguments": {
            "query": "Algeria EU trade agreement FOB CIF incoterms export logistics",
            "filters": {"category": "incoterms"},
            "n": 3
        },
        "esg_statement": {
            "query": "organic ESG anti-greenwashing sustainability claims food EU",
            "filters": {"category": "esg"},
            "n": 3
        },
        "hs_code_suggestion": {
            "query": "HS code 1509 fats oils classification customs chapter 15",
            "filters": {"category": "customs"},
            "n": 2
        },
        "compliance_notes": {
            "query": "EU food labeling 1169/2011 organic 2018/848 requirements Algeria",
            "filters": {"market": "eu"},
            "n": 4
        }
    },
    "product2_couscous": {
        "commercial_description": {
            "query": "couscous durum wheat semolina EU food export B2B",
            "filters": {"category": "regulation"},
            "n": 4
        },
        "buyer_benefits": {
            "query": "food labeling EU allergens shelf life durability",
            "filters": {"category": "regulation"},
            "n": 3
        },
        "export_arguments": {
            "query": "Algeria EU cereal food export trade agreement access",
            "filters": {"category": "incoterms"},
            "n": 3
        },
        "esg_statement": {
            "query": "ESG traceability food agricultural batch origin no certifications",
            "filters": {"category": "esg"},
            "n": 3
        },
        "hs_code_suggestion": {
            "query": "HS code 1902 cereal pasta couscous preparation classification",
            "filters": {"category": "customs"},
            "n": 2
        },
        "compliance_notes": {
            "query": "EU food labeling durum wheat allergens mandatory requirements",
            "filters": {"category": "regulation"},
            "n": 4
        }
    },
    "product3_essential_oil": {
        "commercial_description": {
            "query": "essential oil export B2B commercial cosmetics chemical",
            "filters": {"category": "regulation"},
            "n": 4
        },
        "buyer_benefits": {
            "query": "ISO 9001 quality management GC-MS analysis cosmetics certification",
            "filters": {"category": "certification"},
            "n": 3
        },
        "export_arguments": {
            "query": "Algeria essential oil export Gulf EU chemical trade",
            "filters": {"category": "incoterms"},
            "n": 3
        },
        "esg_statement": {
            "query": "ESG wild harvested natural origin traceability cosmetics",
            "filters": {"category": "esg"},
            "n": 3
        },
        "hs_code_suggestion": {
            "query": "HS code 3301 essential oils cosmetics classification customs",
            "filters": {"category": "customs"},
            "n": 2
        },
        "compliance_notes": {
            "query": "dangerous goods IMDG flammable essential oils CLP 1272/2008 SDS",
            "filters": {"category": "regulation"},
            "n": 4
        }
    }
}

# ================================================================================
# UTILS
# ================================================================================

def build_safe_prompt_context(data: dict) -> dict:
    """Sanitize product data."""
    SENSITIVE = {
        "price_indicative", "price_currency", "payment_conditions",
        "volume_discounts", "monthly_capacity", "product_sku",
        "commercial_contact_name", "commercial_contact_email",
        "commercial_contact_phone", "quality_contact_name",
        "quality_contact_email",
    }
    return {k: v for k, v in data.items() if k not in SENSITIVE}

async def generate_section(section_name, product_data, retrieved_context=""):
    template = PROMPT_TEMPLATES[section_name]
    
    # Prep variables for formatting
    product_json = json.dumps(build_safe_prompt_context(product_data), indent=2)
    
    # Specific fields for ESG and HS Code
    verified_certs = [c["name"] for c in product_data.get("certifications", []) if c.get("verified")]
    
    user_prompt = template["user"].format(
        retrieved_context=retrieved_context,
        product_data_as_json=product_json,
        product_name_en=product_data.get("product_name_en", ""),
        composition=product_data.get("composition", ""),
        hs_code=product_data.get("hs_code", ""),
        raw_material_origin=product_data.get("raw_material_origin", ""),
        batch_traceability=product_data.get("batch_traceability", ""),
        verified_certifications_list=", ".join(verified_certs) or "None",
        tests_performed=product_data.get("tests_performed", ""),
        environmental_impact=product_data.get("environmental_impact", "None declared"),
        social_commitments=product_data.get("social_commitments", "None declared")
    )
    
    full_prompt = f"SYSTEM: {template['system']}\n\nUSER: {user_prompt}"
    
    t0 = time.time()
    try:
        response = await _generate(full_prompt)
        latency = int((time.time() - t0) * 1000)
        return response, latency
    except Exception as e:
        latency = int((time.time() - t0) * 1000)
        return f"[ERROR: {str(e)}]", latency

def parse_llm_json(response, section_name):
    """Try to parse JSON array from LLM response."""
    try:
        cleaned = response.strip()
        if cleaned.startswith("```"):
            cleaned = cleaned.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
        return json.loads(cleaned), None
    except Exception as e:
        return response, f"JSON parse error in {section_name}: {str(e)}"

# ================================================================================
# MAIN EXECUTION
# ================================================================================

async def run_evaluation():
    os.makedirs("outputs/round1_no_rag", exist_ok=True)
    os.makedirs("outputs/round2_with_rag", exist_ok=True)
    
    retrieval_log = {}
    
    # ------------------------------------------------------------------------
    # ROUND 1 — NO RAG
    # ------------------------------------------------------------------------
    print("Starting Round 1 (No RAG)...")
    for product in PRODUCTS:
        print(f"  Processing {product['id']}...")
        results = {
            "product": product["data"]["product_name_en"],
            "round": "no_rag",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "sections": {},
            "metrics": {},
            "parse_errors": []
        }
        
        section_names = list(PROMPT_TEMPLATES.keys())
        for sn in section_names:
            res, lat = await generate_section(sn, product["data"], "")
            if sn in ["buyer_benefits", "export_arguments"]:
                val, err = parse_llm_json(res, sn)
                results["sections"][sn] = val
                if err:
                    results["parse_errors"].append(err)
            else:
                results["sections"][sn] = res
            results["metrics"][sn] = {"latency_ms": lat}
            await asyncio.sleep(5) # Avoid rate limits
            
        with open(f"outputs/round1_no_rag/{product['id']}_no_rag.json", "w", encoding="utf-8") as f:
            json.dump(results, f, indent=2, ensure_ascii=False)

    # ------------------------------------------------------------------------
    # ROUND 2 — WITH RAG
    # ------------------------------------------------------------------------
    print("Starting Round 2 (With RAG)...")
    retrieval_log = {}
    
    for product in PRODUCTS:
        print(f"  Processing {product['id']}...")
        results = {
            "product": product["data"]["product_name_en"],
            "round": "with_rag",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "sections": {},
            "metrics": {},
            "parse_errors": []
        }
        retrieval_log[product["id"]] = {}
        
        section_names = list(PROMPT_TEMPLATES.keys())
        
        for sn in section_names:
            # RETRIEVAL
            q_info = RETRIEVAL_QUERIES[product["id"]][sn]
            print(f"    Retrieving for {sn}...")
            
            # Use filters if available
            filter_cat = q_info["filters"].get("category")
            filter_mkt = q_info["filters"].get("market")
            
            ret_result = retrieve_context(
                query=q_info["query"],
                n_results=q_info["n"],
                filter_category=filter_cat,
                filter_market=filter_mkt
            )
            
            # Log retrieval
            log_entry = {
                "query": q_info["query"],
                "filters": q_info["filters"],
                "n_results_requested": q_info["n"],
                "chunks_returned": [],
                "total_found": len(ret_result["chunks"]),
                "zero_results": len(ret_result["chunks"]) == 0,
                "retrieval_warning": len(ret_result["chunks"]) == 0
            }
            
            for chunk in ret_result["chunks"]:
                log_entry["chunks_returned"].append({
                    "chunk_id": chunk["metadata"].get("source", "unknown"),
                    "title": chunk["metadata"].get("title", "unknown"),
                    "category": chunk["metadata"].get("category", "unknown"),
                    "confidence": chunk.get("confidence", "unknown"),
                    "relevance_score": chunk.get("relevance_score", 0.0),
                    "content_preview": chunk["content"][:200] + "..."
                })
            
            retrieval_log[product["id"]][sn] = log_entry
            
            # Format context
            context_str = format_retrieved_context(ret_result["chunks"])
            
            # GENERATE SEQUENTIALLY
            res, lat = await generate_section(sn, product["data"], context_str)
            
            if sn in ["buyer_benefits", "export_arguments"]:
                val, err = parse_llm_json(res, sn)
                results["sections"][sn] = val
                if err:
                    results["parse_errors"].append(err)
            else:
                results["sections"][sn] = res
            results["metrics"][sn] = {"latency_ms": lat}
            await asyncio.sleep(2) # Avoid rate limits
            
        with open(f"outputs/round2_with_rag/{product['id']}_with_rag.json", "w", encoding="utf-8") as f:
            json.dump(results, f, indent=2, ensure_ascii=False)

    with open("outputs/round2_with_rag/retrieval_log.json", "w", encoding="utf-8") as f:
        json.dump(retrieval_log, f, indent=2, ensure_ascii=False)

    # ------------------------------------------------------------------------
    # REPORT GENERATION
    # ------------------------------------------------------------------------
    print("Generating Comparison Report...")
    await generate_comparison_report()

async def generate_comparison_report():
    report = []
    report.append("========================================================================")
    report.append("RAG CONTENT QUALITY EVALUATION REPORT")
    report.append("ExportConnect AI Knowledge Base")
    report.append("========================================================================\n")

    for i, product in enumerate(PRODUCTS, 1):
        pid = product["id"]
        pname = product["data"]["product_name_en"]
        
        with open(f"outputs/round1_no_rag/{pid}_no_rag.json", "r", encoding="utf-8") as f:
            r1 = json.load(f)
        with open(f"outputs/round2_with_rag/{pid}_with_rag.json", "r", encoding="utf-8") as f:
            r2 = json.load(f)
        with open("outputs/round2_with_rag/retrieval_log.json", "r", encoding="utf-8") as f:
            ret_log = json.load(f)
            
        report.append(f"PRODUCT {i}: {pname}")
        report.append("========================================================================\n")
        
        for sn in PROMPT_TEMPLATES.keys():
            report.append(f"SECTION {sn.upper().replace('_', ' ')}")
            report.append("-" * 72)
            report.append("WITHOUT RAG (Round 1):")
            val1 = r1["sections"][sn]
            if isinstance(val1, list):
                for idx, item in enumerate(val1, 1):
                    report.append(f"  {idx}. {item}")
            else:
                report.append(val1)
            
            report.append("\nWITH RAG (Round 2):")
            val2 = r2["sections"][sn]
            if isinstance(val2, list):
                for idx, item in enumerate(val2, 1):
                    report.append(f"  {idx}. {item}")
            else:
                report.append(val2)
            
            report.append("\nCHUNKS RETRIEVED IN ROUND 2:")
            log = ret_log[pid][sn]
            if not log["chunks_returned"]:
                report.append("  ZERO RESULTS: yes")
            else:
                report.append("  ZERO RESULTS: no")
                for idx, c in enumerate(log["chunks_returned"], 1):
                    report.append(f"  {idx}. chunk_id: {c['chunk_id']} | title: {c['title']} | score: {c['relevance_score']} | confidence: {c['confidence']}")
            
            report.append("\nCONTENT ANALYSIS:")
            # Basic analysis (placeholders for manual review but doing some automated counts)
            report.append(f"  Specific regulations cited WITHOUT RAG: [Review Manually]")
            report.append(f"  Specific regulations cited WITH RAG:    [Review Manually]")
            report.append(f"  Word count WITHOUT: {len(str(val1).split())} | Word count WITH: {len(str(val2).split())}")
            report.append("  Quality improvement: [Requires Manual Verification]")
            report.append("\n" + "-" * 72 + "\n")

    # Summary
    report.append("========================================================================")
    report.append("OVERALL EVALUATION SUMMARY")
    report.append("========================================================================\n")
    report.append("SECTION-LEVEL RESULTS (across all 3 products):")
    for sn in PROMPT_TEMPLATES.keys():
        report.append(f"  {sn}: [EVALUATE MANUALLY]")
    
    report.append("\nRETRIEVAL QUALITY ANALYSIS:\n")
    # Calculate stats from log
    with open("outputs/round2_with_rag/retrieval_log.json", "r", encoding="utf-8") as f:
        ret_log = json.load(f)
    
    total_q = 0
    strong_q = 0
    weak_q = 0
    zero_q = 0
    
    gaps = []
    
    for pid in ret_log:
        for sn in ret_log[pid]:
            total_q += 1
            log = ret_log[pid][sn]
            if log["zero_results"]:
                zero_q += 1
                gaps.append(f"Product: {pid}, Section: {sn}, Query: {log['query']}")
            else:
                max_score = max([c["relevance_score"] for c in log["chunks_returned"]])
                if max_score > 0.6:
                    strong_q += 1
                elif max_score > 0.3:
                    weak_q += 1
                else:
                    zero_q += 1 # Technically very weak is a gap

    report.append(f"  Total retrieval queries executed: {total_q}")
    report.append(f"  Queries with strong results (>0.6): {strong_q} ({int(strong_q/total_q*100)}%)")
    report.append(f"  Queries with weak results (0.3-0.6): {weak_q} ({int(weak_q/total_q*100)}%)")
    report.append(f"  Queries with zero results: {zero_q} ({int(zero_q/total_q*100)}%)")
    
    report.append("\nZERO-RESULT QUERIES (Knowledge Base Gaps):")
    if not gaps:
        report.append("  None.")
    else:
        for gap in gaps:
            report.append(f"  - {gap}")
            
    report.append("\nFINAL VERDICT: [Requires Manual Review of the Output Above]")
    report.append("\n========================================================================")
    report.append("END OF EVALUATION REPORT")
    report.append("========================================================================\n")

    final_text = "\n".join(report)
    with open("outputs/COMPARISON_REPORT.txt", "w", encoding="utf-8") as f:
        f.write(final_text)
    
    print("\n" + "="*80)
    print("RAG EVALUATION COMPLETE")
    print("="*80)
    print(f"Report saved to: outputs/COMPARISON_REPORT.txt")
    print("="*80 + "\n")

if __name__ == "__main__":
    asyncio.run(run_evaluation())
