import httpx

data = {
    'company_name': 'Test Company',
    'company_country': 'Algeria',
    'product_name_fr': 'Huile d olive vierge',
    'product_sku': 'TEST-001',
    'country_of_origin': 'Algeria',
    'target_markets': '["EU"]',
    'certifications': '[]',
    'company_export_years': '',
    'units_per_carton': '',
    'cartons_per_pallet': ''
}

r = httpx.post('http://127.0.0.1:8000/api/v1/generate', data=data)
print(r.status_code, r.text)
