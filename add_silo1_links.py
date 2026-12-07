#!/usr/bin/env python3
"""Add internal links to Silo 1 child pages"""

# File 1: understanding-card-conditions.html
conditions_file = "gradeforge/static/guides/understanding-card-conditions.html"
with open(conditions_file, 'r', encoding='utf-8') as f:
    content = f.read()

# Link 1: Add context link for grading fundamentals in intro paragraph
old_text1 = '<p>All major grading companies use the 1-10 numerical scale to designate card condition. While the scale is standardized, different companies may interpret grades slightly differently. This guide focuses on the PSA standard, which is the market leader.</p>'
new_text1 = '<p>All major grading companies use the 1-10 numerical scale to designate card condition. While the scale is standardized, different companies may interpret grades slightly differently. For a deeper understanding of how grading works, see <a href="/guide/how-card-grading-works">how card grading works</a>. This guide focuses on the PSA standard, which is the market leader.</p>'

if old_text1 in content:
    content = content.replace(old_text1, new_text1)
    print("[+] Added link to how-card-grading-works in intro")
else:
    print("[-] Could not find intro paragraph for grading fundamentals link")

# Link 2: Add context link for centering when discussing evaluation criteria
old_text2 = '<li>Evaluate centering ratios</li>'
new_text2 = '<li><a href="/guide/understanding-centering">Evaluate centering ratios</a></li>'

if old_text2 in content:
    content = content.replace(old_text2, new_text2)
    print("[+] Added link to understanding-centering in evaluation criteria")
else:
    print("[-] Could not find centering evaluation criteria")

# Link 3: Add context link for Gem Mint 10 economics in the PSA 10 section heading
old_text3 = '<h2>PSA 10 — Gem Mint</h2>'
new_text3 = '<h2><a href="/guide/gem-mint-10" style="text-decoration: none; color: inherit;">PSA 10 — Gem Mint</a></h2>'

if old_text3 in content:
    content = content.replace(old_text3, new_text3)
    print("[+] Added link to gem-mint-10 in PSA 10 heading")
else:
    print("[-] Could not find PSA 10 heading for gem-mint-10 link")

with open(conditions_file, 'w', encoding='utf-8') as f:
    f.write(content)

print(f"\nUpdated {conditions_file}")

# File 2: understanding-centering.html
centering_file = "gradeforge/static/guides/understanding-centering.html"
with open(centering_file, 'r', encoding='utf-8') as f:
    content = f.read()

# Link 1: Add context link to grading fundamentals
old_text = '<p>Centering is one of the most critical factors in card grading. It measures how well the card\'s image is positioned within the card\'s physical borders.'
if old_text in content:
    new_text = '<p>Centering is one of the most critical factors in card grading. It measures how well the card\'s image is positioned within the card\'s physical borders. <a href="/guide/how-card-grading-works">Understanding how card grading works</a> provides context for why centering matters so much.'
    content = content.replace(old_text, new_text)
    print("[+] Added link to how-card-grading-works in centering intro")
else:
    print("[-] Could not find centering intro paragraph")

# Link 2: Add link to calculator
old_text2 = '<p>Perfect centering is 50/50 - exactly equal space on all sides. Most cards deviate from this ideal.'
if old_text2 in content:
    new_text2 = '<p>Perfect centering is 50/50 - exactly equal space on all sides. Most cards deviate from this ideal. Use our <a href="/calculator">centering calculator</a> to measure your cards accurately.'
    content = content.replace(old_text2, new_text2)
    print("[+] Added link to calculator tool")
else:
    print("[-] Could not find perfect centering text")

with open(centering_file, 'w', encoding='utf-8') as f:
    f.write(content)

print(f"Updated {centering_file}")

# File 3: identifying-counterfeits.html
counterfeits_file = "gradeforge/static/guides/identifying-counterfeits.html"
with open(counterfeits_file, 'r', encoding='utf-8') as f:
    content = f.read()

# Link 1: Add context link to grading
old_text = '<p>Counterfeit cards are fake copies of valuable cards. With rare and expensive cards commanding premium prices, counterfeiters create convincing fakes to defraud collectors.'
if old_text in content:
    new_text = '<p>Counterfeit cards are fake copies of valuable cards. With rare and expensive cards commanding premium prices, counterfeiters create convincing fakes to defraud collectors. This directly impacts the <a href="/guide/how-card-grading-works">grading process</a> and authentication requirements.'
    content = content.replace(old_text, new_text)
    print("[+] Added link to grading process in counterfeits")
else:
    print("[-] Could not find counterfeits intro paragraph")

with open(counterfeits_file, 'w', encoding='utf-8') as f:
    f.write(content)

print(f"Updated {counterfeits_file}")
