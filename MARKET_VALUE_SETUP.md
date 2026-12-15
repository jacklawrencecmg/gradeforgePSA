# Market Value Analysis Setup Guide

GemGradeIQ now includes cost-benefit analysis for grading decisions. This guide explains how to set up TCGPlayer API integration.

## Features

After analyzing a card, the system now shows:

1. **Raw Card Value** - Current TCGPlayer market price
2. **Grading Cost** - PSA grading fee (tier-based: $12-$100)
3. **Estimated Graded Value** - What the card would be worth at the predicted grade
4. **Grade-Specific Values** - Potential value at grades 6-10
5. **ROI Analysis** - Net profit/loss if graded
6. **Recommendation** - GRADE IT vs SELL RAW decision

## Setup Instructions

### 1. Get TCGPlayer API Credentials

1. Go to https://tcgplayer.com/account/settings/api
2. Sign in or create a free account
3. Click "Generate API Key"
4. Copy your **API Key** and **Partner Code**

### 2. Configure GemGradeIQ

Add your credentials to `gradeforge.env`:

```bash
TCGPLAYER_API_KEY=your_api_key_here
TCGPLAYER_PARTNER_CODE=your_partner_code_here
```

### 3. Test the Integration

After analyzing a card, check the response for `market_analysis`:

```json
{
  "id": "analysis_id",
  "gem": { ... },
  "market_analysis": {
    "market_value": {
      "product_id": 12345,
      "product_name": "Charizard Base Set 4/102",
      "market_price": 150.00,
      "low_price": 140.00,
      "high_price": 180.00
    },
    "grading_roi": {
      "raw_value": 150.00,
      "grading_cost": 25.00,
      "predicted_grade": 9,
      "estimated_graded_value": 285.00,
      "net_profit": 110.00,
      "roi_percentage": 73.33,
      "recommendation": "GRADE IT - Strong ROI",
      "break_even_grade": 8,
      "grade_values": {
        "6": 85.50,
        "7": 142.50,
        "8": 213.75,
        "9": 285.00,
        "10": 300.00
      }
    }
  }
}
```

## How the ROI Calculator Works

### Grading Cost Tiers (PSA Standard)

| Tier | Cost | Card Value Range | Turnaround |
|------|------|------------------|-----------|
| Tier 1 | $12 | Up to $100 | 20 days |
| Tier 2 | $25 | $100-$1,000 | 15 days |
| Tier 3 | $50 | $1,000-$10,000 | 10 days |
| Tier 4 | $100 | $10,000+ | 5 days (Express) |

### Grade-to-Price Multipliers

Based on historical PSA grade premiums:

- **Grade 6** (Excellent-Mint): 30% of PSA 10 value
- **Grade 7** (Near Mint): 50% of PSA 10 value
- **Grade 8** (NM-MT): 75% of PSA 10 value
- **Grade 9** (Mint): 95% of PSA 10 value
- **Grade 10** (Gem Mint): 100% (baseline)

### Recommendation Logic

**GRADE IT - Strong ROI**: Profit > 10% of raw value
- Example: Raw $100 card gains >$10 from grading

**GRADE IT - Slight upside**: Profit > $0 but < 10%
- Example: Raw $100 card gains $5-10 from grading

**BORDERLINE - Sell raw or grade for collection**: Loss < 50% of grading cost
- Example: Grading costs $25 but only lose $10-12

**SELL RAW - Don't grade**: Loss > 50% of grading cost
- Example: Grading would cost $25 but card only gains $5

## Card Categories

The system currently supports:

- **Pokemon TCG** (Category 1) - All Pokemon sets and parallels
- **Topps** (Sports - Category varies by product)
- **Panini** (Sports - Category varies by product)

For sports cards, the category ID may need adjustment based on specific product releases.

## Supported Card Types

### Pokemon
- Base Set, Jungle, Fossil, Shadowless
- Modern sets (Scarlet & Violet, Sword & Shield, etc.)
- Special editions and parallels

### Sports (Topps/Panini)
- Baseball cards (Topps, Panini Prizm)
- Football cards (Panini, Topps Chrome)
- Hockey cards
- Basketball cards

## Troubleshooting

### "No market_analysis in response"

**Causes:**
1. API key not set in `gradeforge.env`
2. Card not found on TCGPlayer
3. API rate limit hit (wait 60 seconds)
4. Network error (check logs)

**Solutions:**
- Verify credentials are correct: `echo $TCGPLAYER_API_KEY`
- Check server logs: `tail -f gradeforge.log`
- Try a different card name spelling
- Restart the application

### "market_price: 0"

**Causes:**
1. Card too new or too obscure for TCGPlayer database
2. Incorrect card name or set matching
3. TCGPlayer listing out of stock

**Solution:**
- Manually check https://tcgplayer.com
- Try alternative card names or set abbreviations
- Contact TCGPlayer support if listing is missing

## Customizing Grading Costs

Edit the `PSA_GRADING_COSTS` dict in `gradeforge/value_analysis.py` to reflect current PSA pricing:

```python
PSA_GRADING_COSTS = {
    "tier1": {"cost": 12, "max_value": 100, "turnaround_days": 20},
    "tier2": {"cost": 25, "max_value": 1000, "turnaround_days": 15},
    "tier3": {"cost": 50, "max_value": 10000, "turnaround_days": 10},
    "tier4": {"cost": 100, "max_value": 100000, "turnaround_days": 5},
}
```

## Customizing Grade Multipliers

Edit the `GRADE_VALUE_MULTIPLIERS` dict to adjust how grade premiums are calculated:

```python
GRADE_VALUE_MULTIPLIERS = {
    6: 0.3,    # 30% of PSA 10 value
    7: 0.5,    # 50% of PSA 10 value
    8: 0.75,   # 75% of PSA 10 value
    9: 0.95,   # 95% of PSA 10 value
    10: 1.0,   # 100% (baseline)
}
```

Adjust these values based on actual market data for your card type.

## API Rate Limits

TCGPlayer free tier has reasonable rate limits:
- 1000 requests per day
- ~40 requests per hour

The system caches results to minimize API calls:
- Product lookups: Cached 24 hours
- Price data: Cached 4 hours

## Next Steps

1. Set up your TCGPlayer API credentials
2. Analyze a card and check for `market_analysis` in results
3. Verify the ROI recommendation makes sense
4. Customize grading costs/multipliers for your market
5. Display market analysis in your frontend results page

## Security Notes

- Never commit `gradeforge.env` with real API keys to version control
- API keys are only used server-side, never sent to client
- Results are cached to reduce API calls and improve privacy
- No card data is stored with TCGPlayer
