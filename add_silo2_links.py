#!/usr/bin/env python3
"""Add internal links to Silo 2 child pages - Grading Economics"""

# File 1: is-my-card-worth-grading.html
worth_grading_file = "gradeforge/static/guides/is-my-card-worth-grading.html"
with open(worth_grading_file, 'r', encoding='utf-8') as f:
    content = f.read()

# Link 1: Add context link to grading economics
if 'Worth' in content and 'grading' in content.lower():
    old_text = 'The core question: Is the value increase from grading worth the cost?'
    new_text = 'The core question: Is the value increase from grading worth the cost? Understanding <a href="/guide/understanding-grading-economics">grading economics</a> helps answer this.'
    if old_text in content:
        content = content.replace(old_text, new_text)
        print("[+] Added link to grading economics in worth-grading intro")
    else:
        print("[-] Could not find worth-grading intro text")

# Link 2: Add link to profitability calculator
old_text2 = 'You can use our Profitability Calculator to evaluate any card:'
new_text2 = 'You can use our <a href="/profitability-calc">Profitability Calculator</a> to evaluate any card:'
if old_text2 in content:
    content = content.replace(old_text2, new_text2)
    print("[+] Added link to profitability calculator")
else:
    print("[-] Could not find calculator reference")

# Link 3: Add link to raw vs graded values
old_text3 = 'The value difference between raw and graded is key'
new_text3 = 'The <a href="/guide/raw-vs-graded-card-values">value difference between raw and graded</a> is key'
if old_text3 in content:
    content = content.replace(old_text3, new_text3)
    print("[+] Added link to raw vs graded values")
else:
    print("[-] Could not find value difference text")

with open(worth_grading_file, 'w', encoding='utf-8') as f:
    f.write(content)

print(f"Updated {worth_grading_file}\n")

# File 2: raw-vs-graded-values.html
raw_graded_file = "gradeforge/static/guides/raw-vs-graded-values.html"
with open(raw_graded_file, 'r', encoding='utf-8') as f:
    content = f.read()

# Link 1: Add context link to economics
old_text = 'The economics of grading depend on card rarity and market demand'
new_text = 'The economics of grading depend on card rarity and market demand. See our guide on <a href="/guide/understanding-grading-economics">understanding grading economics</a> for broader context.'
if old_text in content:
    content = content.replace(old_text, new_text)
    print("[+] Added link to grading economics in raw-graded intro")
else:
    print("[-] Could not find raw-graded economics text")

# Link 2: Add link to Gem Mint 10
old_text2 = 'High grades like PSA 10 command premium prices'
new_text2 = '<a href="/guide/gem-mint-10">High grades like PSA 10</a> command premium prices'
if old_text2 in content:
    content = content.replace(old_text2, new_text2)
    print("[+] Added link to Gem Mint 10")
else:
    print("[-] Could not find PSA 10 premium text")

# Link 3: Add link to calculator
old_text3 = 'Calculate your potential profit using our Profitability Calculator'
new_text3 = '<a href="/profitability-calc">Calculate your potential profit</a> using our Profitability Calculator'
if old_text3 in content:
    content = content.replace(old_text3, new_text3)
    print("[+] Added link to profitability calculator")
else:
    print("[-] Could not find calculator mention")

with open(raw_graded_file, 'w', encoding='utf-8') as f:
    f.write(content)

print(f"Updated {raw_graded_file}\n")

# File 3: gem-mint-10.html
gem_mint_file = "gradeforge/static/guides/gem-mint-10.html"
with open(gem_mint_file, 'r', encoding='utf-8') as f:
    content = f.read()

# Link 1: Add link to grading economics context
old_text = 'PSA 10 represents the pinnacle of card grading'
new_text = 'PSA 10 represents the pinnacle of card grading, commanding significant premiums in <a href="/guide/understanding-grading-economics">grading economics</a>'
if old_text in content:
    content = content.replace(old_text, new_text)
    print("[+] Added link to grading economics in gem-mint intro")
else:
    print("[-] Could not find gem-mint intro text")

# Link 2: Add link to centering
old_text2 = 'Perfect centering is essential for a PSA 10'
new_text2 = '<a href="/guide/understanding-centering">Perfect centering</a> is essential for a PSA 10'
if old_text2 in content:
    content = content.replace(old_text2, new_text2)
    print("[+] Added link to centering in gem-mint")
else:
    print("[-] Could not find centering requirement text")

# Link 3: Add link to conditions
old_text3 = 'Gem Mint condition means virtually flawless'
new_text3 = '<a href="/guide/understanding-card-conditions">Gem Mint condition</a> means virtually flawless'
if old_text3 in content:
    content = content.replace(old_text3, new_text3)
    print("[+] Added link to card conditions in gem-mint")
else:
    print("[-] Could not find gem-mint condition text")

with open(gem_mint_file, 'w', encoding='utf-8') as f:
    f.write(content)

print(f"Updated {gem_mint_file}\n")

# File 4: popular-card-types.html
popular_file = "gradeforge/static/guides/popular-card-types.html"
with open(popular_file, 'r', encoding='utf-8') as f:
    content = f.read()

# Link 1: Add link to grading economics
old_text = 'Different card types have different value profiles'
new_text = 'Different card types have different value profiles. See <a href="/guide/understanding-grading-economics">understanding grading economics</a> for market analysis.'
if old_text in content:
    content = content.replace(old_text, new_text)
    print("[+] Added link to grading economics in popular-types intro")
else:
    print("[-] Could not find popular-types economics text")

# Link 2: Add link to worth grading
old_text2 = 'Some card types are worth grading more than others'
new_text2 = 'Some card types <a href="/guide/is-my-card-worth-grading">are worth grading</a> more than others'
if old_text2 in content:
    content = content.replace(old_text2, new_text2)
    print("[+] Added link to is-my-card-worth-grading")
else:
    print("[-] Could not find worth-grading mention in popular-types")

# Link 3: Add link to raw vs graded
old_text3 = 'Value differences vary by card type'
new_text3 = '<a href="/guide/raw-vs-graded-card-values">Value differences vary by card type</a>'
if old_text3 in content:
    content = content.replace(old_text3, new_text3)
    print("[+] Added link to raw vs graded in popular-types")
else:
    print("[-] Could not find value differences text in popular-types")

with open(popular_file, 'w', encoding='utf-8') as f:
    f.write(content)

print(f"Updated {popular_file}\n")

print("\nSilo 2 child pages update complete!")
print("Summary:")
print("- is-my-card-worth-grading.html: Links added")
print("- raw-vs-graded-values.html: Links added")
print("- gem-mint-10.html: Links added")
print("- popular-card-types.html: Links added")
