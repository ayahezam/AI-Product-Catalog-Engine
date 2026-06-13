import requests

url = "http://127.0.0.1:8000/api/v1/catalogue/generate"

data = {
    "company_name": "Sarl CEBON",
    "company_country": "Algeria",
    "company_tagline": "Pure Algerian Excellence",
    "company_main_activity": "Production of spreads and food products",
    "company_export_years": "15",
    "company_history": "Produced by Sarl CEBON, located at Zone Industrielle Arbal, Oued Tlelat, Oran, Algeria.",
    "company_industrial_capacity": "High volume production facility.",
    "company_quality_vision": "Top quality.",
    "company_esg_commitments": "Eco-friendly.",
    "company_served_markets": '["EU", "Africa"]',

    "product_name_fr": "Produit Test",
    "product_name_en": "Test Product",
    "product_sku": "SKU-12345",
    "hs_code": "150920",
    "brand": "CEBON",
    "country_of_origin": "Algeria",
    "composition": "100% natural ingredients",
    "dimensions": "10x10x10",
    "net_weight": "500g",
    "gross_weight": "600g",
    "tolerances": "+/- 5%",
    "applicable_norms": "ISO",
    "shelf_life": "24 months",
    "expiry_date": "Best before 24 months from production",
    "storage_conditions": "Cool dry place",

    "price_currency": "EUR",
    "price_indicative": "15.00",
    "payment_conditions": "30% advance, 70% LC",
    "volume_discounts": "5% on 10 pallets",
    "volume_flexibility": "Flexible scaling up to 20 pallets per month",
    "target_markets": '["EU"]',
    "requested_languages": "en"
}

# Create a dummy image
with open("dummy_product.jpg", "wb") as f:
    f.write(b'\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00\xff\xdb\x00\x43\x00\x08\x06\x06\x07\x06\x05\x08\x07\x07\x07\x09\x09\x08\n\x0c\x14\r\x0c\x0b\x0b\x0c\x19\x12\x13\x0f\x14\x1d\x1a\x1f\x1e\x1d\x1a\x1c\x1c $.\' ",#\x1c\x1c(7),01444\x1f\'9=82<.342\xff\xd9')

files = {
    "product_photos": ("dummy_product.jpg", open("dummy_product.jpg", "rb"), "image/jpeg")
}

response = requests.post(url, data=data, files=files)
print(response.status_code)
print(response.text)
