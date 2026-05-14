import os
import asyncio
import sys
import json
from pathlib import Path
from dotenv import load_dotenv

# Load .env first
load_dotenv()

# Add root directory to sys.path
root_dir = Path("c:/Users/ASUS/Music/group project/exportconnect-ai-engine")
sys.path.append(str(root_dir))
# Add individual module paths to help with relative imports inside services
sys.path.append(str(root_dir / "modules" / "vision"))
sys.path.append(str(root_dir / "modules" / "nlp"))
sys.path.append(str(root_dir / "modules" / "catalogue"))

async def test_extraction():
    print("\n" + "="*50)
    print("TESTING EXTRACTION MODULE (Vision + AI Structurer)")
    print("="*50)
    
    from modules.vision.services.ocr_engine import OCREngineFactory
    from modules.vision.services.ai_structurer import extract_ai_fields
    
    image_path = root_dir / "uploads/demo-company-123/demo-product-oil-1/product_photo.png"
    if not image_path.exists():
        print(f"Error: Image not found at {image_path}")
        return

    with open(image_path, "rb") as f:
        img_bytes = f.read()

    # 1. OCR Extraction with Fallback
    print("\n[1/2] OCR Phase...")
    factory = OCREngineFactory()
    try:
        # We'll use a mock text if OCRSpace/Paddle fails to avoid blocking the test
        # but the logic itself should run.
        text, confidence, engine, _ = factory.extract_text_with_fallback(img_bytes, min_confidence=0.1)
        print(f"  [OK] Engine: {engine}")
        print(f"  [OK] Confidence: {confidence:.2f}")
        print(f"  [OK] Extracted Text Snippet: {text[:80]}...")
    except Exception as e:
        print(f"  [!] OCR Error (probably missing dependencies or keys): {e}")
        text = "Huile de coco vierge extra. Marque: Algerian Pure Naturals. Poids net: 500ml. Origine: Bejaia, Algérie. Certifié Bio par Ecocert."
        print(f"  [i] Using mock OCR text for AI structuring test: {text}")

    # 2. AI Structuring (Turning OCR text into JSON via Gemini)
    print("\n[2/2] AI Structuring Phase (Gemini)...")
    try:
        # extract_ai_fields(text, regex_results, rule_results, image_bytes_list)
        result = extract_ai_fields(text, {}, {}, [img_bytes])
        
        if "_error" in result:
            print(f"  [!] Structurer Error: {result['_error']}")
        else:
            print("  [OK] Successfully structured product data!")
            gen = result.get("_raw", {}).get("general_info", {})
            tech = result.get("_raw", {}).get("technical_specs", {})
            
            print(f"    - Product Name: {gen.get('product_name')}")
            print(f"    - Brand:        {gen.get('brand')}")
            print(f"    - Net Weight:   {tech.get('net_weight')}")
            print(f"    - Origin:       {gen.get('origin')}")
            
            # Print full JSON for verification
            # print(json.dumps(result["_raw"], indent=2))
    except Exception as e:
        print(f"  [!] Structurer Crashed: {e}")

async def test_translation():
    print("\n" + "="*50)
    print("TESTING TRANSLATION MODULE (NLP Service)")
    print("="*50)
    
    from modules.nlp.services.translation import translate_raw_text
    
    sample_texts = [
        "Huile de coco vierge extra, pression à froid sans additifs.",
        "Idéal pour la cuisson et les soins de la peau.",
        "Certifié Agriculture Biologique (Ecocert)."
    ]
    
    print("\nTranslating batch to English and Arabic...")
    for text in sample_texts:
        print(f"\nSource (FR): {text}")
        try:
            # translate_raw_text(text, target_langs)
            # This uses Mistral -> Gemini -> Groq -> Google Translate chain
            results = await translate_raw_text(text, ["en", "ar"])
            
            en_val = results.get("en", {}).get("value", "N/A")
            ar_val = results.get("ar", {}).get("value", "N/A")
            
            print(f"  -> EN: {en_val}")
            print(f"  -> AR: {ar_val}")
            
        except Exception as e:
            print(f"  [!] Translation Failed: {e}")

async def main():
    print("Starting Module Verification...")
    await test_extraction()
    await test_translation()
    print("\nVerification Complete.")

if __name__ == "__main__":
    asyncio.run(main())
