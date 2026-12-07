#!/usr/bin/env python3
"""Add internal links to Silo 3 child pages and all pillar pages - Version 2"""

import re

# File 1: preparing-cards-submission.html (Silo 3 Pillar)
prep_file = "static/guides/preparing-cards-submission.html"
with open(prep_file, 'r', encoding='utf-8') as f:
    content = f.read()

changes = 0

# Add link to storage best practices
if 'storing' in content.lower() and 'protecting-storing-cards' not in content:
    # Find "storing" or "storage" mention and link it
    if re.search(r'\bstorage\b', content, re.IGNORECASE):
        content = re.sub(
            r'\bstorage\b(?!\w)',
            '<a href="/guide/protecting-storing-cards">storage</a>',
            content, count=1, flags=re.IGNORECASE
        )
        changes += 1
        print("[+] Added storage link to preparing-cards-submission")

# Add link to centering calculator
if 'centering' in content.lower() and '/calculator' not in content[:5000]:
    if re.search(r'measure.*centering', content, re.IGNORECASE):
        content = re.sub(
            r'measure centering',
            'measure centering using our <a href="/calculator">centering calculator</a>',
            content, count=1, flags=re.IGNORECASE
        )
        changes += 1
        print("[+] Added calculator link to preparing-cards-submission")

# Add link to advanced strategies
if 'advanced' in content.lower() and 'advanced-grading-strategies' not in content:
    # Try to add reference in context
    if 'strategy' in content.lower():
        content = re.sub(
            r'grading strategy',
            '<a href="/guide/advanced-grading-strategies">grading strategy</a>',
            content, count=1, flags=re.IGNORECASE
        )
        changes += 1
        print("[+] Added advanced strategies link to preparing-cards-submission")

with open(prep_file, 'w', encoding='utf-8') as f:
    f.write(content)

if changes == 0:
    print("[-] preparing-cards-submission.html: Limited text matches found")

# File 2: protecting-storing-cards.html (Silo 3 Child 1)
protecting_file = "static/guides/protecting-storing-cards.html"
with open(protecting_file, 'r', encoding='utf-8') as f:
    content = f.read()

changes = 0

# Add link to preparation guide
if 'preparation' in content.lower() and 'preparing-cards-submission' not in content:
    content = re.sub(
        r'\bpreparation\b',
        '<a href="/guide/preparing-cards-submission">preparation</a>',
        content, count=1, flags=re.IGNORECASE
    )
    changes += 1
    print("[+] Added preparation link to protecting-storing-cards")

# Add link to advanced strategies
if 'storage' in content.lower() and 'advanced-grading' not in content:
    # Try linking "storage optimization" if it exists
    if 'optim' in content.lower():
        content = re.sub(
            r'storage.*optim',
            'storage with <a href="/guide/advanced-grading-strategies">advanced optimization strategies</a>, ',
            content, count=1, flags=re.IGNORECASE
        )
        changes += 1
        print("[+] Added advanced strategies link to protecting-storing-cards")
    else:
        # Try just linking "storage"
        content = re.sub(
            r'\bstorage\b(?! and)',
            '<a href="/guide/advanced-grading-strategies">proper storage</a>',
            content, count=1, flags=re.IGNORECASE
        )
        changes += 1
        print("[+] Added advanced strategies link to protecting-storing-cards (storage ref)")

with open(protecting_file, 'w', encoding='utf-8') as f:
    f.write(content)

if changes == 0:
    print("[-] protecting-storing-cards.html: Limited text matches found")

# File 3: advanced-grading-strategies.html (Silo 3 Child 2)
strategies_file = "static/guides/advanced-grading-strategies.html"
with open(strategies_file, 'r', encoding='utf-8') as f:
    content = f.read()

changes = 0

# Add links for strategies
if 'condition' in content.lower() and 'understanding-card-conditions' not in content:
    # Try to link only once
    if re.search(r'\bcondition\b(?!\w)', content, re.IGNORECASE):
        # Find first instance NOT in a URL
        result = re.sub(
            r'\bcondition\b(?!\w)',
            '<a href="/guide/understanding-card-conditions">condition</a>',
            content, count=1, flags=re.IGNORECASE
        )
        if result != content:
            content = result
            changes += 1
            print("[+] Added conditions link to advanced-grading-strategies")

if 'preparation' in content.lower() and 'preparing-cards-submission' not in content:
    result = re.sub(
        r'\bpreparation\b',
        '<a href="/guide/preparing-cards-submission">preparation</a>',
        content, count=1, flags=re.IGNORECASE
    )
    if result != content:
        content = result
        changes += 1
        print("[+] Added preparation link to advanced-grading-strategies")

with open(strategies_file, 'w', encoding='utf-8') as f:
    f.write(content)

if changes == 0:
    print("[-] advanced-grading-strategies.html: Limited text matches found")

# File 4: ai-card-grading.html (Silo 3 Child 3)
ai_file = "static/guides/ai-card-grading.html"
with open(ai_file, 'r', encoding='utf-8') as f:
    content = f.read()

changes = 0

# Add links for AI grading
if 'condition' in content.lower() and 'understanding-card-conditions' not in content:
    result = re.sub(
        r'\bcondition\b(?!\w)',
        '<a href="/guide/understanding-card-conditions">condition</a>',
        content, count=1, flags=re.IGNORECASE
    )
    if result != content:
        content = result
        changes += 1
        print("[+] Added conditions link to ai-card-grading")

if 'preparation' in content.lower() and 'preparing-cards-submission' not in content:
    result = re.sub(
        r'\bpreparation\b',
        '<a href="/guide/preparing-cards-submission">preparation</a>',
        content, count=1, flags=re.IGNORECASE
    )
    if result != content:
        content = result
        changes += 1
        print("[+] Added preparation link to ai-card-grading")

with open(ai_file, 'w', encoding='utf-8') as f:
    f.write(content)

if changes == 0:
    print("[-] ai-card-grading.html: Limited text matches found")

# File 5: understanding-grading-economics.html (Silo 2 Pillar - add more links)
economics_file = "static/guides/understanding-grading-economics.html"
with open(economics_file, 'r', encoding='utf-8') as f:
    content = f.read()

changes = 0

# Add links to child pages if not already present
if 'is-my-card-worth-grading' not in content:
    # Try to add in a relevant section
    if 'worth' in content.lower() and 'grading' in content.lower():
        # Find first mention of "worth grading" or similar
        result = re.sub(
            r'worth.*grading',
            '<a href="/guide/is-my-card-worth-grading">worth grading</a>',
            content, count=1, flags=re.IGNORECASE
        )
        if result != content:
            content = result
            changes += 1
            print("[+] Added is-my-card-worth-grading link to economics pillar")

if 'raw vs' in content.lower() and 'raw-vs-graded' not in content:
    result = re.sub(
        r'raw\s+vs\.?\s+grad',
        '<a href="/guide/raw-vs-graded-values">raw vs. graded</a>',
        content, count=1, flags=re.IGNORECASE
    )
    if result != content:
        content = result
        changes += 1
        print("[+] Added raw-vs-graded link to economics pillar")

with open(economics_file, 'w', encoding='utf-8') as f:
    f.write(content)

if changes == 0:
    print("[-] understanding-grading-economics.html: Limited text matches found")

print("\nSilo 3 and Pillar page updates complete!")
