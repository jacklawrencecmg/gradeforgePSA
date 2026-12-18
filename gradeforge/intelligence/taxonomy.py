"""Controlled search vocabulary. A term alone never certifies a release or rarity."""
from __future__ import annotations

import re
import unicodedata


def norm(value):
    text = unicodedata.normalize("NFKD", str(value or "")).casefold()
    text = "".join(c for c in text if not unicodedata.combining(c))
    return " ".join(re.findall(r"[^\W_]+", text.replace("’", "").replace("'", ""), re.UNICODE))


def values(text):
    return [v.strip() for v in text.split("|") if v.strip()]


MANUFACTURERS = values("Topps|Fanatics|Panini|Upper Deck|Leaf|Wild Card|Sage|Press Pass|Fleer|Pacific|Score|Pinnacle|SkyBox|Classic|Pro Set|Action Packed|Sport Kings|Rittenhouse|Cryptozoic|Bandai|Konami|Wizards of the Coast|Ravensburger|Bushiroad|Fantasy Flight Games|The Pokémon Company International|The Pokémon Company|Media Factory|Legend Story Studios|Square Enix|Donruss|Bowman|O-Pee-Chee")

# A product is grouped by its printed brand, independent of release manufacturer.
PRODUCTS = {
    "Topps": values("Flagship|Series 1|Series 2|Update|Chrome|Chrome Update|Chrome Sapphire|Chrome Black|Cosmic Chrome|Finest|Finest Flashbacks|Inception|Sterling|Museum Collection|Dynasty|Definitive|Tribute|Transcendent|Triple Threads|Five Star|Diamond Icons|Tier One|Heritage|Heritage High Number|Archives|Stadium Club|Stadium Club Chrome|Allen & Ginter|Gypsy Queen|Fire|Gallery|Gold Label|Big League|Pro Debut|Pristine|Luminaries|Signature Series|Topps Now|Living Set|Project 70|Project 2020|Topps Baseball"),
    "Bowman": values("Bowman|Bowman Chrome|Bowman Draft|Bowman Sapphire|Bowman Chrome Sapphire|Bowman Sterling|Bowman Platinum|Bowman's Best|Bowman Inception|Bowman University"),
    "Panini": values("Prizm|Select|Mosaic|Contenders|Contenders Optic|National Treasures|Flawless|Immaculate|Impeccable|Eminence|Panini One|One and One|Origins|Absolute|Phoenix|Revolution|Rookies & Stars|Limited|Certified|Spectra|Obsidian|Black|Gold Standard|Illusions|Chronicles|Crown Royale|Court Kings|Noir|Encased|Elite|Prestige|Score|Luminance|Playbook|Plates & Patches|XR|Zenith|Recon|Hoops|Hoops Premium Stock|Status|Threads|Marquee|Crusade|Titanium|Timeless Treasures|Pinnacle"),
    "Donruss": values("Donruss|Donruss Optic|Clearly Donruss"),
    "Upper Deck": values("Series 1|Series 2|Extended Series|SP Authentic|SPx|The Cup|Premier|Ultimate Collection|Black Diamond|Artifacts|Allure|Metal Universe|SkyBox|Stature|Credentials|Ice|Clear Cut|Trilogy|Synergy|MVP|Exquisite"),
    "O-Pee-Chee": values("O-Pee-Chee|O-Pee-Chee Platinum"),
    "Pokémon": ["Pokémon TCG"],
}
GAMES = values("Pokémon|Magic: The Gathering|Yu-Gi-Oh!|One Piece|Disney Lorcana|Dragon Ball Super|Digimon|Flesh and Blood|Star Wars Unlimited|Weiss Schwarz|Final Fantasy|Union Arena|Cardfight!! Vanguard")
for game in GAMES[1:]:
    PRODUCTS[game] = [game]
DOMAINS = values("Baseball|Football|Basketball|Hockey|Soccer|Golf|Tennis|Racing|Wrestling|Boxing|Cricket|Formula 1|Entertainment|Non-Sports") + GAMES
TERMS = {
    "parallel": values("Base|Refractor|Silver Refractor|X-Fractor|Superfractor|Atomic Refractor|Prism Refractor|Pulsar|Mojo|Speckle|Shimmer|Mini Diamond|Wave|RayWave|Lava|Lava Wave|Sapphire|Aqua|Negative|Sepia|Pink|Prism|Sonar|Logofractor|FrozenFractor|Tacofractor|Checkerboard|Geometric|Gold Refractor|Gold Wave|Silver Prizm|Hyper|Disco|Fast Break|No Huddle|Choice|Scope|Tri-Color|Velocity|Cracked Ice|Ice|Sparkle|Reactive|Mosaic|Genesis|Honeycomb|Peacock|Zebra|Tiger Stripe|Elephant|Snake Skin|Dragon Scale|Nebula|Galactic|Cosmic|Cubic|Astro|Groove|Fractal|Impact|Sunburst|Futura|Gold Vinyl|Gold Flash|Black Finite|Rainbow|Red Wave|Blue Wave|Green Wave|Orange Wave|Pink Refractor|Purple Refractor|Aqua Refractor|Blue Refractor|Green Refractor|Orange Refractor|Black Refractor|Red Refractor"),
    "color": values("Silver|Gold|Red|Blue|Green|Purple|Orange|Yellow|Pink|Aqua|Teal|Bronze|Copper|Platinum|Black|White|Rainbow|Multicolor"),
    "finish": values("Matte|Gloss|High Gloss|UV-Coated|Chrome|Metallic Foil|Holographic Foil|Rainbow Foil|Etched Foil|Textured Foil|Embossed|Debossed|Lenticular|Glitter|Reflective|Acetate|Transparent Plastic|Canvas|Fabric|Wood|Leather|Metal|Foil|Holofoil|Reverse Holofoil|Cosmos Holo|Galaxy Holo|Non-Holo"),
    "pattern": values("Wave|RayWave|Checkerboard|Geometric|Speckle|Zebra|Tiger Stripe|Shimmer|Cracked Ice|Mojo|Prism|Poké Ball|Master Ball|Disco|Honeycomb|Pulsar|Snake Skin|Mini Diamond|Atomic|Lava"),
    "construction": values("Standard Cardstock|Thick Cardstock|Layered Cardstock|Die-Cut|Booklet|Shadowbox|Memorabilia|Patch|Jersey|Shield|Logoman|Laundry Tag|Manufactured Patch|Relic|Printing Plate|Sticker Autograph|On-Card Autograph|Cut Signature|Acetate|Embossed|Borderless"),
    "insert": values("Kaboom!|Downtown|Color Blast|Manga|Stained Glass|Blank Slate|Night Moves|Explosive|Starcade|Alter Ego|Artistic Selection|Aurora|En Fuego|Net Marvels|My House!|Uptown|Micro Mosaic|Rookie Premiere|Jambalaya|Precious Metal Gems|Home Field Advantage|Hidden Gems|Heavy Lumber|Golden Mirror|Ultra Violet All-Stars|Radiating Rookies|Helix|Young Guns|Young Guns Canvas"),
    "variation": values("Base|Insert|Short Print|Super Short Print|Ultra Short Print|Image Variation|Photo Variation|Error|Corrected Error|Case Hit|Box Hit|Redemption|Rookie|Rookie Debut|Prospect|First Bowman|Autograph Variation|Memorabilia Variation|Alternate Art|Full Art|Stamped Promo|Prerelease|Borderless"),
    "channel": values("Retail|Hobby|First Off the Line|Promotional|Retail Exclusive|Hobby Exclusive|Promotional Exclusive|Prerelease|Exclusive Promo"),
    "autograph": values("Autograph|Sticker Autograph|On-Card Autograph|Cut Signature"),
    "memorabilia": values("Memorabilia|Patch|Jersey|Shield|Logoman|Laundry Tag|Manufactured Patch|Relic"),
    "edition": values("First Edition|Shadowless|Unlimited|Limited Edition|Promo|Stamped Promo|Prerelease"),
    "era": values("Base Set|Jungle|Fossil|Gym|Team Rocket|Neo|Legendary Collection|e-Card|EX|Diamond & Pearl|Platinum|HeartGold & SoulSilver|Black & White|XY|Sun & Moon|Sword & Shield|Scarlet & Violet|Mega Evolution"),
    "gameplay": values("EX|ex|GX|V|VMAX|VSTAR"),
    "artwork": values("Full Art|Alternate Art|Trainer Gallery|Galarian Gallery|Borderless"),
    "tier": values("Concourse|Premier Level|Club Level|Suite Level|Field Level|Courtside|Mezzanine"),
    "language": values("English|Japanese|French|German|Spanish|Italian|Portuguese|Korean|Simplified Chinese|Traditional Chinese|Dutch|Thai|Indonesian|Russian"),
}
RARITIES = {
    "Pokémon": "Common|Uncommon|Rare|Double Rare|Illustration Rare|Special Illustration Rare|Ultra Rare|Hyper Rare|Secret Rare|Rainbow Rare|Amazing Rare|Radiant Rare|Shiny Rare|Art Rare|Special Art Rare|Holo Rare",
    "Magic: The Gathering": "Common|Uncommon|Rare|Mythic Rare|Special",
    "Yu-Gi-Oh!": "Common|Rare|Super Rare|Ultra Rare|Secret Rare|Ghost Rare|Quarter Century Secret Rare",
    "Disney Lorcana": "Common|Uncommon|Rare|Super Rare|Legendary|Enchanted",
    "One Piece": "Leader|Common|Uncommon|Rare|Super Rare|Secret Rare|Special",
    "Flesh and Blood": "Common|Rare|Super Rare|Majestic|Legendary|Fabled",
    "Star Wars Unlimited": "Common|Uncommon|Rare|Legendary",
    "Weiss Schwarz": "Double Rare|Rare|Super Rare|Special",
    "Cardfight!! Vanguard": "Triple Rare|Double Rare|Rare|Common",
    "Final Fantasy": "Common|Rare|Hero|Legend",
    "Digimon": "Common|Uncommon|Rare|Super Rare|Secret Rare",
    "Dragon Ball Super": "Common|Uncommon|Rare|Super Rare|Secret Rare|God Rare",
    "Union Arena": "Common|Uncommon|Rare|Super Rare",
}
GAME_FINISHES = {"Magic: The Gathering": "Traditional Foil|Surge Foil|Etched Foil|Galaxy Foil",
                 "Yu-Gi-Oh!": "Starlight Rare|Parallel Rare|Ultimate Rare",
                 "Pokémon": "Holofoil|Reverse Holofoil|Cosmos Holo|Galaxy Holo|Non-Holo",
                 "Disney Lorcana": "Cold Foil|Foil", "Flesh and Blood": "Cold Foil|Rainbow Foil"}
