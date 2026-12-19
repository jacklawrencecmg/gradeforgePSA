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

# Expanded discovery vocabulary. These are search terms, not release assertions.
def _extend(target, key, additions):
    target[key] = list(dict.fromkeys([*target.get(key, []), *values(additions)]))

MANUFACTURERS.extend(n for n in values("Onyx|TriStar|In The Game|Parkhurst|Inkworks|Breygent|TCMA|Star Company|Goudey|Play Ball|Media Factory|Amigo|Decipher|Wizards of the Coast|Bandai Namco|Bushiroad|Riot Games") if n not in MANUFACTURERS)
_extend(PRODUCTS,"Topps","Chrome Platinum Anniversary|Chrome Logofractor|Chrome Sonic|Chrome Ben Baller|Chrome Mega Box|Allen & Ginter Chrome|Heritage Minor League|Opening Day|Holiday|Brooklyn Collection|Japan Edition|UK Edition|Mini|3D|Project 100|Throwback Thursday|Montgomery Club|Match Attax|Turbo Attax|Merlin|Merlin Chrome|Formula 1 Chrome|Star Wars Chrome|Garbage Pail Kids|Wacky Packages|Archives Signature Series")
_extend(PRODUCTS,"Bowman","Bowman Draft Sapphire|Bowman University Chrome|Bowman University Best|Bowman University Inception|Bowman Mega Box|Bowman Chrome Mega Box|Bowman First Edition|Bowman International|Bowman Originals|Bowman Heritage|Bowman Ascensions")
_extend(PRODUCTS,"Panini","Prizm Draft Picks|Prizm Monopoly|Prizm Deca|Prizm Black|Select Draft Picks|Mosaic Draft Picks|Mosaic Choice|Mosaic Fast Break|Contenders Draft Picks|Chronicles Draft Picks|Playoff|Legacy|Unparalleled|Majestic|Momentum|Totally Certified|Complete|Excalibur|Innovation|Intrigue|Gala|Aficionado|Studio|Instant|Adrenalyn XL|Elements|Father's Day|Black Friday|National Convention|White Box")
_extend(PRODUCTS,"Donruss","Donruss Elite|Donruss Choice")
_extend(PRODUCTS,"Upper Deck","SP Game Used|SP Signature Edition|SPx Finite|Parkhurst|Be A Player|Fleer Ultra|Fleer Showcase|Fleer Metal|Flair Showcase")
_extend(PRODUCTS,"Fleer","Fleer|Ultra|Tradition|Showcase|Metal|Flair|E-X2000|E-X2001|E-X Century")
_extend(PRODUCTS,"Pacific","Pacific|Crown Royale|Prism|Revolution|Aurora|Paramount|Vanguard|Private Stock|Titanium")
_extend(PRODUCTS,"Leaf","Metal|Trinity|Ultimate|Valiant|Flash|Exotic|Electrum|Lumber")
_extend(PRODUCTS,"Pinnacle","Pinnacle|Certified|Totally Certified|Select Certified")
for game in values("Dragon Ball Super Fusion World|Gundam Card Game|Grand Archive|Altered|Battle Spirits Saga|Force of Will|MetaZoo|Sorcery: Contested Realm|Shadowverse Evolve|Universus|Riftbound"):
    if game not in GAMES:
        GAMES.append(game)
        DOMAINS.append(game)
    PRODUCTS.setdefault(game,[game])
_extend(TERMS,"parallel","Gold Wave Refractor|Magenta Speckle Refractor|Purple Speckle Refractor|Aqua Lava Refractor|Blue Sonar Refractor|Green Sonar Refractor|Green Wave Refractor|Blue Wave Refractor|Orange Wave Refractor|Red Wave Refractor|Black RayWave|Gold RayWave|Red RayWave|Purple Sonar|Big Apple Refractor|White Sparkle|Red Sparkle|Blue Sparkle|Green Sparkle|Black Pandora|Gold Pandora|Choice Tiger|Choice Nebula|Choice Peacock|Choice Dragon Scale|Electric Etch|White Contra|Press Proof|Press Proof Premium|Aqueous Test|Career Stat Line|Season Stat Line|Artist Proof|Gold Medallion|Platinum Medallion|Mirror Gold|Mirror Red|Mirror Blue|Mirror Emerald|Mirror Black|Mirror Platinum|Star Rubies|Star Emeralds|Star Sapphires|Credentials Now|Credentials Future|Legacy Collection|High Gloss|Exclusives|Outburst|Silver Outburst|Red Outburst|Gold Outburst|Seismic Gold|Arctic Freeze|Violet Pixels|Blue Traxx|Emerald Surge|Golden Treasures|Electric Ice|Electric Diamond|Silver Script|Gold Script|Super Script|Vintage Stock|Advanced Stats|Independence Day|Memorial Day Camo|Mother's Day Pink|Father's Day Blue|Rainbow Foil|Gold Foil|Yellow Crackle|Metallic Snowflake|Printing Plates")
_extend(TERMS,"finish","Non-Foil|Traditional Foil|Cold Foil|Surge Foil|Ripple Foil|Textured Foil|Confetti Foil|Halo Foil|Oil Slick Raised Foil|Gilded Foil|Double Rainbow Foil|Fracture Foil|Mana Foil|Raised Foil|Foilboard|Satin|Spot UV|Raised Ink|Dufex|Diffractor|Cracked Ice Holo|Crosshatch Holo|Mirror Holo|Fireworks Holo|Stamped Reverse Holo|Gold Foil|Silver Foil|Full-card Holo|Poké Ball Reverse Holo|Master Ball Reverse Holo")
_extend(TERMS,"pattern","Elephant|Peacock|Dragon Scale|Giraffe|Leopard|Scope|Laser|Velocity|Reactive|Swirl|Camo|Pandora|Kaleidoscope|Confetti|Explosion|Fireworks|Marble|Galactic|Cosmic|Astro|Groove|Fractal|Impact|Cubic|Sunburst|Vortex|Infinite|Angular|Linear|Dots|Squares|Circles|Diamonds|Triangles|Sonar|Nebula|Nucleus|Starfield|Snowflake|Shock|Bubbles|Sparkle|Glitter")
_extend(TERMS,"color","Rose Gold|Turquoise|Cyan|Magenta|Fuchsia|Indigo|Navy|Royal Blue|Sky Blue|Light Blue|Neon Green|Lime Green|Emerald|Ruby|Sapphire")
_extend(TERMS,"construction","Paper|Foilboard|Canvas|Linen|Silk|Leather|Wood|Metal|Stainless Steel|Aluminum|Plastic|Transparent|Translucent|Lenticular|Hologram|Laser-Cut|Foldout|Oversized|Mini|Debossed|Facsimile Autograph|Embedded Object")
_extend(TERMS,"variation","Golden Mirror Image Variation|Lightboard Logo|Missing Nameplate|Missing Signature|Color Swap|Action Variation|Throwback Uniform|French Text|Flip Stock|Reversed Stock|Buyback|Replacement|Deck Exclusive|Tournament Prize|Alternate Artwork")
_extend(TERMS,"insert","Aurora Borealis|Black Color Blast|Color Wheel|On the Horizon|International Downtown|Super Bowl Downtown|Gridiron Marvels|Crunch Time|Razzle Dazzle|Storm Chasers|Overdrive|Translucence|Holo Heroes|Rookie Kings|Splash|Rookie Ticket|Championship Ticket|Playoff Ticket|Cracked Ice Ticket|Super Bowl Ticket|Future Watch")
_extend(TERMS,"channel","Choice|Fast Break|No Huddle|Asia|Mega Box|Blaster|Hobby Jumbo|Breaker Delight|Value Box|Monster Box|Tournament|Staff|League|Championship|Pokémon Center|Regional Exclusive")
_extend(TERMS,"edition","Fourth Print|Deck Exclusive|Staff|League|Championship|World Championships|Black Star Promo|Japanese Promo|Tournament Prize")
_extend(TERMS,"tier","Terrace")
_extend(TERMS,"gameplay","LV.X|Prime|LEGEND|BREAK|TAG TEAM|Mega Evolution|Tera|ACE SPEC")
def _extend_scoped(target, key, additions):
    target[key] = "|".join(dict.fromkeys(values(target.get(key,"")) + values(additions)))
_extend_scoped(RARITIES,"Pokémon","Super Rare|Character Rare|Character Super Rare|Shiny Ultra Rare|Gold Rare")
_extend_scoped(RARITIES,"Yu-Gi-Oh!","Ultimate Rare|Gold Rare|Premium Gold Rare|Gold Secret Rare|Gold Ghost Rare|Collector's Rare|Starlight Rare|Platinum Secret Rare|Platinum Rare|Prismatic Secret Rare|Parallel Rare|Super Parallel Rare|Ultra Parallel Rare|Duel Terminal Parallel Rare|Mosaic Rare|Starfoil Rare|Shatterfoil Rare|Millennium Rare|Millennium Super Rare|Millennium Ultra Rare|Millennium Secret Rare")
_extend_scoped(RARITIES,"Disney Lorcana","Epic|Iconic")
_extend_scoped(RARITIES,"One Piece","Treasure Rare")
_extend_scoped(GAME_FINISHES,"Magic: The Gathering","Non-Foil|Textured Foil|Confetti Foil|Halo Foil|Oil Slick Raised Foil|Gilded Foil|Double Rainbow Foil|Ripple Foil|Raised Foil|Fracture Foil|Mana Foil")
_extend_scoped(GAME_FINISHES,"Pokémon","Cracked Ice Holo|Crosshatch Holo|Confetti Holo|Mirror Holo|Fireworks Holo|Poké Ball Reverse Holo|Master Ball Reverse Holo|Stamped Reverse Holo|Textured Holo")
_extend(TERMS, "insert", "First Appearances|Monikers|Journey of Grogu")
_extend(TERMS, "parallel", "Characters Autograph")
