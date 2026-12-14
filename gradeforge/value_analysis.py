"""Card value analysis and cost-benefit grading recommendations.

Integrates with TCGPlayer API to provide market value data and ROI analysis
for the decision to grade or sell raw.
"""
import requests
import json
from typing import Dict, Optional
from datetime import datetime, timedelta

# PSA Grading Costs (Standard tier)
PSA_GRADING_COSTS = {
    "tier1": {"cost": 12, "max_value": 100, "turnaround_days": 20},
    "tier2": {"cost": 25, "max_value": 1000, "turnaround_days": 15},
    "tier3": {"cost": 50, "max_value": 10000, "turnaround_days": 10},
    "tier4": {"cost": 100, "max_value": 100000, "turnaround_days": 5},
}

# Grade-to-price multipliers (empirical data)
GRADE_VALUE_MULTIPLIERS = {
    6: 0.3, 7: 0.5, 8: 0.75, 9: 0.95, 10: 1.0,
}


class TCGPlayerValueAnalyzer:
    """Fetches card market values from TCGPlayer and analyzes grading ROI."""

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or __import__("os").getenv("TCGPLAYER_API_KEY")
        self.base_url = "https://api.tcgplayer.com/v1.39.0"
        self.session = requests.Session()
        self._cache = {}
        self._cache_time = {}

    def _get_cached(self, key: str, max_age_hours: int = 24) -> Optional[Dict]:
        """Get value from cache if still valid."""
        if key in self._cache:
            cached_time = self._cache_time.get(key)
            if cached_time and (datetime.now() - cached_time) < timedelta(hours=max_age_hours):
                return self._cache[key]
        return None

    def _set_cached(self, key: str, value: Dict) -> None:
        """Store value in cache with timestamp."""
        self._cache[key] = value
        self._cache_time[key] = datetime.now()

    def search_product(self, card_name: str, set_name: str, category: str = "1") -> Optional[Dict]:
        """Search for a card product on TCGPlayer."""
        cache_key = f"product_{category}_{set_name}_{card_name}".lower()
        cached = self._get_cached(cache_key)
        if cached:
            return cached

        if not self.api_key:
            return None

        try:
            search_url = f"{self.base_url}/catalog/products"
            params = {"q": f"{card_name} {set_name}", "categoryId": category, "limit": 1}
            headers = {"Authorization": f"Bearer {self.api_key}"}
            resp = self.session.get(search_url, params=params, headers=headers, timeout=5)
            if resp.status_code != 200:
                return None
            data = resp.json()
            if not data.get("results"):
                return None
            product = data["results"][0]
            self._set_cached(cache_key, product)
            return product
        except (requests.RequestException, json.JSONDecodeError, KeyError):
            return None

    def get_product_prices(self, product_id: int) -> Optional[Dict]:
        """Get current market prices for a product."""
        cache_key = f"prices_{product_id}"
        cached = self._get_cached(cache_key, max_age_hours=4)
        if cached:
            return cached

        if not self.api_key:
            return None

        try:
            prices_url = f"{self.base_url}/pricing/product/{product_id}"
            headers = {"Authorization": f"Bearer {self.api_key}"}
            resp = self.session.get(prices_url, headers=headers, timeout=5)
            if resp.status_code != 200:
                return None
            data = resp.json()
            if not data.get("results"):
                return None
            pricing = data["results"][0]
            self._set_cached(cache_key, pricing)
            return pricing
        except (requests.RequestException, json.JSONDecodeError, KeyError):
            return None

    def lookup_card_value(self, card_name: str, set_name: str, category: str = "1") -> Optional[Dict]:
        """Lookup current raw card value."""
        product = self.search_product(card_name, set_name, category)
        if not product:
            return None
        product_id = product.get("productId")
        prices = self.get_product_prices(product_id)
        if not prices:
            return None
        market_price = prices.get("marketPrice", 0)
        return {
            "product_id": product_id,
            "product_name": product.get("name"),
            "market_price": market_price,
            "low_price": prices.get("lowPrice", 0),
            "high_price": prices.get("highPrice", 0),
            "timestamp": datetime.now().isoformat(),
        }

    def get_grading_cost(self, raw_value: float) -> Dict:
        """Determine PSA grading cost based on card value."""
        for tier_name in ["tier4", "tier3", "tier2", "tier1"]:
            tier = PSA_GRADING_COSTS[tier_name]
            if raw_value <= tier["max_value"]:
                return {
                    "cost": tier["cost"],
                    "tier": tier_name,
                    "turnaround_days": tier["turnaround_days"],
                    "max_insurable_value": tier["max_value"],
                }
        return PSA_GRADING_COSTS["tier4"]

    def analyze_grading_roi(self, raw_value: float, predicted_grade: int) -> Dict:
        """Calculate ROI for grading vs selling raw."""
        if predicted_grade < 6 or predicted_grade > 10:
            return {"error": "Invalid grade (must be 6-10)"}

        grading_cost_info = self.get_grading_cost(raw_value)
        grading_cost = grading_cost_info["cost"]

        # Estimate graded value
        multiplier = GRADE_VALUE_MULTIPLIERS.get(predicted_grade, 0.5)
        psa10_equivalent = raw_value / multiplier if multiplier > 0 else raw_value
        estimated_graded_value = psa10_equivalent * multiplier

        net_profit = estimated_graded_value - raw_value - grading_cost
        roi_percentage = (net_profit / raw_value * 100) if raw_value > 0 else 0

        # Recommendation logic
        if net_profit > raw_value * 0.1:
            recommendation = "GRADE IT - Strong ROI"
        elif net_profit > 0:
            recommendation = "GRADE IT - Slight upside"
        elif net_profit > -grading_cost * 0.5:
            recommendation = "BORDERLINE - Sell raw or grade for collection"
        else:
            recommendation = "SELL RAW - Don't grade"

        # Break-even grade
        break_even_grade = 6
        for grade in range(10, 5, -1):
            if psa10_equivalent * GRADE_VALUE_MULTIPLIERS.get(grade, 0.5) > raw_value + grading_cost:
                break_even_grade = grade
                break

        return {
            "raw_value": round(raw_value, 2),
            "grading_cost": round(grading_cost, 2),
            "grading_tier": grading_cost_info["tier"],
            "turnaround_days": grading_cost_info["turnaround_days"],
            "predicted_grade": predicted_grade,
            "estimated_graded_value": round(estimated_graded_value, 2),
            "psa10_equivalent": round(psa10_equivalent, 2),
            "net_profit": round(net_profit, 2),
            "roi_percentage": round(roi_percentage, 2),
            "recommendation": recommendation,
            "break_even_grade": break_even_grade,
            "grade_values": {
                g: round(psa10_equivalent * GRADE_VALUE_MULTIPLIERS.get(g, 0.5), 2)
                for g in range(6, 11)
            },
        }
