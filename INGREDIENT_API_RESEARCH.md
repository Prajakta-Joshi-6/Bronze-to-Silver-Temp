# Product Ingredient API Research

> **Purpose**: Evaluate APIs for fetching missing product ingredients in the Bronze-to-Silver pipeline  
> **Date**: December 2024  
> **Status**: Research & Comparison

---

## Problem Statement

Some products in the Silver layer have **missing ingredients**. We need a reliable way to fill this data without relying on LLM inference (which risks hallucination for food safety-critical data).

---

## API Options Evaluated

### 1. Open Food Facts API ⭐ Recommended

| Attribute | Details |
|-----------|---------|
| **Endpoint** | `https://world.openfoodfacts.org/api/v2/product/{barcode}` |
| **Cost** | 🟢 **FREE** (open-source, community-driven) |
| **Coverage** | 3M+ products globally |
| **Query Method** | Barcode (EAN/UPC) |
| **Rate Limit** | 100 requests/minute |
| **Documentation** | https://wiki.openfoodfacts.org/API |

**Sample Request:**
```bash
curl "https://world.openfoodfacts.org/api/v2/product/3017620422003.json"
```

**Sample Response:**
```json
{
  "product": {
    "product_name": "Nutella",
    "brands": "Ferrero",
    "ingredients_text": "sugar, palm oil, hazelnuts 13%, fat-reduced cocoa 7.4%, skimmed milk powder 6.6%, whey powder, lecithin, vanillin",
    "ingredients": [
      {"id": "en:sugar", "percent_estimate": 50},
      {"id": "en:palm-oil", "percent_estimate": 20},
      {"id": "en:hazelnut", "percent": 13}
    ],
    "allergens_tags": ["en:milk", "en:nuts"],
    "traces_tags": ["en:gluten", "en:soybeans"]
  }
}
```

**Pros:**
- ✅ Free and open-source
- ✅ Detailed parsed ingredients with percentages
- ✅ Allergens and traces included
- ✅ Already integrated (our Bronze products come from here)
- ✅ Global coverage

**Cons:**
- ❌ Coverage gaps for regional/local products
- ❌ Community-driven = variable data quality
- ❌ Some products have incomplete data

---

### 2. UPC Database API

| Attribute | Details |
|-----------|---------|
| **Endpoint** | `https://api.upcitemdb.com/prod/trial/lookup` |
| **Cost** | 🟡 Free: 100 req/day, Paid: $10-50/month |
| **Coverage** | 500M+ products (US-focused) |
| **Query Method** | UPC/EAN barcode |
| **Documentation** | https://www.upcitemdb.com/wp/docs/main/development/getting-started/ |

**Sample Request:**
```bash
curl -X POST "https://api.upcitemdb.com/prod/trial/lookup" \
  -H "Content-Type: application/json" \
  -d '{"upc": "042100005264"}'
```

**Sample Response:**
```json
{
  "items": [{
    "title": "Cheerios Cereal",
    "brand": "General Mills",
    "description": "Toasted whole grain oat cereal",
    "ingredients": "Whole Grain Oats, Corn Starch, Sugar, Salt, Tripotassium Phosphate, Vitamin E..."
  }]
}
```

**Pros:**
- ✅ Large US product database (500M+)
- ✅ Free tier available
- ✅ Fast response times

**Cons:**
- ❌ Ingredients as plain text only (not parsed)
- ❌ Limited free tier (100/day)
- ❌ US-centric coverage
- ❌ No allergen tags

---

### 3. Edamam Food Database API

| Attribute | Details |
|-----------|---------|
| **Endpoint** | `https://api.edamam.com/api/food-database/v2/parser` |
| **Cost** | 🔴 Paid ($0.0025/call or subscription plans) |
| **Coverage** | 900K+ branded foods + generic foods |
| **Query Method** | Name, barcode, or free text |
| **Documentation** | https://developer.edamam.com/food-database-api |

**Sample Request:**
```bash
curl "https://api.edamam.com/api/food-database/v2/parser?app_id=XXX&app_key=XXX&upc=044000032227"
```

**Sample Response:**
```json
{
  "hints": [{
    "food": {
      "foodId": "food_abc123",
      "label": "Oreo Chocolate Sandwich Cookies",
      "nutrients": {
        "ENERC_KCAL": 488,
        "FAT": 23,
        "CHOCDF": 67
      },
      "brand": "Nabisco",
      "foodContentsLabel": "Unbleached Enriched Flour; Sugar; Palm And/Or Canola Oil..."
    }
  }]
}
```

**Pros:**
- ✅ High accuracy and data quality
- ✅ Nutrition data included
- ✅ Structured ingredient data

**Cons:**
- ❌ Paid service (requires budget approval)
- ❌ API key approval process
- ❌ Smaller branded food database

---

### 4. Nutritionix API

| Attribute | Details |
|-----------|---------|
| **Endpoint** | `https://trackapi.nutritionix.com/v2/search/item` |
| **Cost** | 🔴 Paid (free for non-commercial/academic) |
| **Coverage** | 1M+ branded foods |
| **Query Method** | Barcode, name, or NLP query |
| **Documentation** | https://docs.nutritionix.com/ |

**Sample Response:**
```json
{
  "foods": [{
    "food_name": "KIND Bar",
    "brand_name": "KIND",
    "nf_ingredient_statement": "Almonds, honey, glucose syrup...",
    "nf_calories": 200,
    "full_nutrients": [...]
  }]
}
```

**Pros:**
- ✅ High-quality branded food data
- ✅ NLP query support ("2 eggs and toast")
- ✅ Comprehensive nutrition

**Cons:**
- ❌ Commercial license required for production
- ❌ Ingredients as text, not parsed

---

### 5. Spoonacular API

| Attribute | Details |
|-----------|---------|
| **Endpoint** | `https://api.spoonacular.com/food/products/upc/{upc}` |
| **Cost** | 🟡 Free: 150 req/day, Paid: $29-299/month |
| **Coverage** | Grocery products |
| **Query Method** | UPC barcode |
| **Documentation** | https://spoonacular.com/food-api/docs |

**Sample Request:**
```bash
curl "https://api.spoonacular.com/food/products/upc/041631000564?apiKey=XXX"
```

**Sample Response:**
```json
{
  "id": 22347,
  "title": "Haagen-Dazs Vanilla Ice Cream",
  "brand": "Haagen-Dazs",
  "ingredients": "cream, skim milk, sugar, egg yolks, vanilla extract",
  "importantBadges": ["vegetarian", "gluten_free"],
  "nutrition": {
    "calories": {"value": 270, "unit": "cal"}
  }
}
```

**Pros:**
- ✅ Good grocery coverage
- ✅ Includes dietary badges (vegetarian, gluten-free)
- ✅ Recipe integration capabilities

**Cons:**
- ❌ Limited free tier
- ❌ Ingredients as text only

---

## Comparison Matrix

| API | Cost | Coverage | Ingredients Format | Allergens | Best Use Case |
|-----|------|----------|-------------------|-----------|---------------|
| **Open Food Facts** | FREE | 3M+ global | ✅ Parsed + text | ✅ Yes | Primary source |
| **UPC Database** | Free/Paid | 500M+ US | ❌ Text only | ❌ No | US fallback |
| **Edamam** | Paid | 900K+ | ✅ Parsed | ⚠️ Limited | High accuracy needs |
| **Nutritionix** | Paid | 1M+ | ❌ Text | ⚠️ Limited | Nutrition focus |
| **Spoonacular** | Free/Paid | Grocery | ❌ Text | ✅ Badges | Recipe apps |

---

## Recommendation

### Proposed Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    Ingredient Enrichment                     │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│  1. PRIMARY: Open Food Facts API                            │
│     └─ Query by barcode                                     │
│     └─ Extract: ingredients_text, ingredients[], allergens  │
│     └─ Cost: FREE                                           │
│                                                             │
│  2. FALLBACK: Flag for Manual Review                        │
│     └─ Create DQ issue: "MISSING_INGREDIENTS"               │
│     └─ Queue for human verification                         │
│                                                             │
│  3. NEVER: LLM Inference                                    │
│     └─ Food safety risk (hallucination)                     │
│     └─ Regulatory/liability concerns                        │
│                                                             │
└─────────────────────────────────────────────────────────────┘
```

### Why Open Food Facts?

1. **Already Integrated** - Our Bronze products come from Open Food Facts
2. **Zero Cost** - No API fees or budget approval needed
3. **Real Data** - Community-verified, not AI-generated
4. **Parsed Ingredients** - Structured with percentages, not just text
5. **Allergen Data** - Critical for food safety compliance
6. **Global Coverage** - Works for international products

### Implementation Effort

| Approach | Effort | Accuracy | Cost |
|----------|--------|----------|------|
| Open Food Facts enrichment | 1-2 days | High | Free |
| Add UPC Database fallback | +1 day | Medium | Free tier |
| Integrate Edamam | 3-4 days | High | Requires budget |

---

## Next Steps

1. [ ] Team decision on API choice
2. [ ] Prototype Open Food Facts enrichment tool
3. [ ] Define handling for products not found in any API
4. [ ] Update DQ rules for ingredient validation

---

## Appendix: Sample Integration Code

```python
import requests

def fetch_ingredients_from_openfoodfacts(barcode: str) -> dict:
    """
    Fetch product ingredients from Open Food Facts API.
    
    Args:
        barcode: Product barcode (EAN/UPC)
        
    Returns:
        dict with ingredients_text, ingredients_parsed, allergens
    """
    url = f"https://world.openfoodfacts.org/api/v2/product/{barcode}.json"
    
    response = requests.get(url, timeout=10)
    
    if response.status_code != 200:
        return {"found": False, "error": "API error"}
    
    data = response.json()
    
    if data.get("status") != 1:
        return {"found": False, "error": "Product not found"}
    
    product = data.get("product", {})
    
    return {
        "found": True,
        "ingredients_text": product.get("ingredients_text"),
        "ingredients_parsed": product.get("ingredients", []),
        "allergens": product.get("allergens_tags", []),
        "traces": product.get("traces_tags", [])
    }
```

---

*Document prepared for team review and decision-making.*

