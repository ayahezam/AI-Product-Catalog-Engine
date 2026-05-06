"""
ExportConnect — Image Generation Engine.
Generates professional product photographs using Gemini API,
with Pillow placeholder fallback.
"""

import os
import base64
from pathlib import Path
import structlog

logger = structlog.get_logger(__name__)


def _get_gemini_key() -> str:
    """Retrieve GEMINI_API_KEY from settings or environment."""
    try:
        from config import get_settings
        settings = get_settings()
        return getattr(settings, "GEMINI_API_KEY", "") or ""
    except Exception:
        return os.environ.get("GEMINI_API_KEY", "")


async def generate_product_image(
    product_name: str,
    product_category: str = "",
    composition: str = "",
    packaging_type: str = "",
    country_of_origin: str = "Algeria",
    output_path: str = "",
    company_id: str = "",
    product_id: str = "",
) -> dict:
    """
    Generates a professional product photograph using Gemini API.
    Falls back to Pillow placeholder if Gemini unavailable.

    Returns:
    {
      "success": bool,
      "image_path": str,
      "generation_method": "gemini" | "pillow_placeholder",
      "prompt_used": str | None,
      "error": str | None
    }
    """
    # Determine output path
    if not output_path:
        output_dir = Path("uploads") / (company_id or "default") / (product_id or "product")
        output_dir.mkdir(parents=True, exist_ok=True)
        output_path = str(output_dir / "product_photo.png")
    else:
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)

    gemini_key = _get_gemini_key()

    # Try Gemini first
    if gemini_key:
        try:
            return await _generate_with_gemini(
                product_name=product_name,
                packaging_type=packaging_type,
                country_of_origin=country_of_origin,
                output_path=output_path,
                api_key=gemini_key,
            )
        except Exception as e:
            logger.error("gemini_image_generation_failed", error=str(e))

    # Fallback to Pillow placeholder
    return _generate_pillow_placeholder(
        product_name=product_name,
        country_of_origin=country_of_origin,
        output_path=output_path,
    )


async def _generate_with_gemini(
    product_name: str,
    packaging_type: str,
    country_of_origin: str,
    output_path: str,
    api_key: str,
) -> dict:
    """Generate product image using Gemini 2.0 Flash image generation."""
    import google.generativeai as genai

    prompt = f"""Professional product photography for a B2B export catalogue.
Product: {product_name}
Packaging: {packaging_type}
Origin: {country_of_origin}

Style requirements:
- Pure white background, studio lighting
- Single product centered in frame
- Sharp focus, high detail
- Professional commercial photography style
- No text, no labels visible, no watermarks
- Suitable for international B2B export catalogue
- Photorealistic, not illustrated
"""

    genai.configure(api_key=api_key)
    model = genai.GenerativeModel("gemini-2.0-flash-preview-image-generation")

    response = model.generate_content(
        prompt,
        generation_config=genai.GenerationConfig(
            temperature=0.7,
        )
    )

    for part in response.candidates[0].content.parts:
        if part.inline_data is not None:
            image_data = base64.b64decode(part.inline_data.data)
            with open(output_path, "wb") as f:
                f.write(image_data)

            logger.info(
                "gemini_image_generated",
                product=product_name,
                path=output_path,
            )

            return {
                "success": True,
                "image_path": output_path,
                "generation_method": "gemini",
                "prompt_used": prompt,
                "error": None,
            }

    raise RuntimeError("Gemini response contained no image data")


def _generate_pillow_placeholder(
    product_name: str,
    country_of_origin: str,
    output_path: str,
) -> dict:
    """Generate a clean placeholder image using Pillow."""
    from PIL import Image, ImageDraw, ImageFont

    img = Image.new("RGB", (800, 800), color=(248, 250, 252))
    draw = ImageDraw.Draw(img)

    # Light gray border rectangle
    draw.rectangle([40, 40, 760, 760], outline=(203, 213, 225), width=2)

    # Product category icon area (geometric shape)
    draw.rectangle([300, 200, 500, 500], outline=(148, 163, 184), width=2)

    # Load fonts
    try:
        font_name = ImageFont.truetype("arial.ttf", 28)
        font_origin = ImageFont.truetype("arial.ttf", 20)
        font_note = ImageFont.truetype("arial.ttf", 16)
    except Exception:
        font_name = font_origin = font_note = ImageFont.load_default()

    # Product name text centered
    name_text = product_name[:30]
    draw.text((400, 560), name_text, fill=(51, 65, 85), anchor="mm", font=font_name)

    # Country of origin
    draw.text((400, 600), country_of_origin, fill=(100, 116, 139), anchor="mm", font=font_origin)

    # Note
    draw.text((400, 720), "Image not provided", fill=(148, 163, 184), anchor="mm", font=font_note)

    img.save(output_path)

    logger.info(
        "pillow_placeholder_generated",
        product=product_name,
        path=output_path,
    )

    return {
        "success": True,
        "image_path": output_path,
        "generation_method": "pillow_placeholder",
        "prompt_used": None,
        "error": None,
    }
