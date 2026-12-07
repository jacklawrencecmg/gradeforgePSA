#!/usr/bin/env python3
"""Add remaining internal links to Silo 2 and Silo 3 pages"""

import re

print("Adding internal links to remaining Silo 2 and Silo 3 pages...\n")

# File: gem-mint-10.html
gem_file = "gradeforge/static/guides/gem-mint-10.html"
with open(gem_file, 'r', encoding='utf-8') as f:
    content = f.read()

# Add inline links
changes = 0

# Link 1: Economics context in introduction
if 'PSA 10 represents the pinnacle' in content and '/guide/understanding-grading-economics' not in content[:500]:
    content = content.replace(
        'PSA 10 represents the pinnacle of card grading and collecting.',
        'PSA 10 represents the pinnacle of card grading and collecting. See <a href="/guide/understanding-grading-economics">understanding grading economics</a> for context on PSA 10 value premiums.'
    )
    changes += 1
    print("[+] Added economics link to gem-mint-10 introduction")

# Link 2: Centering requirement
if 'perfect centering' in content.lower():
    old_text = 'perfect centering'
    new_text = '<a href="/guide/understanding-centering">perfect centering</a>'
    if old_text in content and new_text not in content:
        # Replace first occurrence only
        content = content.replace(old_text, new_text, 1)
        changes += 1
        print("[+] Added centering link to gem-mint-10")

# Link 3: Condition definition
if 'flawless condition' in content:
    old_text = 'flawless condition'
    new_text = '<a href="/guide/understanding-card-conditions">flawless condition</a>'
    if new_text not in content:
        content = content.replace(old_text, new_text, 1)
        changes += 1
        print("[+] Added conditions link to gem-mint-10")

with open(gem_file, 'w', encoding='utf-8') as f:
    f.write(content)

if changes == 0:
    print("[-] gem-mint-10.html: No matches found for inline links")

# File: popular-card-types.html
popular_file = "gradeforge/static/guides/popular-card-types.html"
with open(popular_file, 'r', encoding='utf-8') as f:
    content = f.read()

changes = 0

# Link 1: Economics context
if 'different card types' in content.lower() and 'understanding-grading-economics' not in content:
    # Find and replace in context
    pattern = r'(Different card types.*?[.!?])'
    match = re.search(pattern, content, re.IGNORECASE | re.DOTALL)
    if match:
        old = match.group(1)
        new = old.rstrip('.!?') + '. See <a href="/guide/understanding-grading-economics">understanding grading economics</a> for market analysis.'
        content = content.replace(old, new, 1)
        changes += 1
        print("[+] Added economics link to popular-card-types")

with open(popular_file, 'w', encoding='utf-8') as f:
    f.write(content)

if changes == 0:
    print("[-] popular-card-types.html: No matches found")

# File: protecting-storing-cards.html
protecting_file = "gradeforge/static/guides/protecting-storing-cards.html"
with open(protecting_file, 'r', encoding='utf-8') as f:
    content = f.read()

changes = 0

# Add links for storage guide
if 'condition' in content.lower():
    if '<a href="/guide/understanding-card-conditions">condition</a>' not in content:
        # Find first mention of "condition preservation" or similar
        if 'preserve' in content.lower() and 'condition' in content.lower():
            content = re.sub(r'\bcondition\b(?!\w)',
                           '<a href="/guide/understanding-card-conditions">condition</a>',
                           content, count=1)
            changes += 1
            print("[+] Added conditions link to protecting-storing-cards")

with open(protecting_file, 'w', encoding='utf-8') as f:
    f.write(content)

if changes == 0:
    print("[-] protecting-storing-cards.html: No matches found")

# File: advanced-grading-strategies.html
strategies_file = "gradeforge/static/guides/advanced-grading-strategies.html"
with open(strategies_file, 'r', encoding='utf-8') as f:
    content = f.read()

changes = 0

# Add links for strategies
if 'prepare' in content.lower() or 'prepare' in content.lower():
    if 'preparing-cards-submission' not in content:
        # Try to add link in preparation context
        if 'preparation' in content.lower():
            content = re.sub(r'preparation',
                           '<a href="/guide/preparing-cards-submission">preparation</a>',
                           content, count=1, flags=re.IGNORECASE)
            changes += 1
            print("[+] Added preparation link to advanced-grading-strategies")

with open(strategies_file, 'w', encoding='utf-8') as f:
    f.write(content)

if changes == 0:
    print("[-] advanced-grading-strategies.html: No matches found")

# File: ai-card-grading.html
ai_file = "gradeforge/static/guides/ai-card-grading.html"
with open(ai_file, 'r', encoding='utf-8') as f:
    content = f.read()

changes = 0

# Add links for AI grading
if 'condition' in content.lower() or 'prepare' in content.lower():
    if 'understanding-card-conditions' not in content and 'condition' in content.lower():
        content = re.sub(r'\bcondition\b(?!\w)',
                       '<a href="/guide/understanding-card-conditions">condition</a>',
                       content, count=1)
        changes += 1
        print("[+] Added conditions link to ai-card-grading")

with open(ai_file, 'w', encoding='utf-8') as f:
    f.write(content)

if changes == 0:
    print("[-] ai-card-grading.html: No matches found")

print("\nSilo 2 and Silo 3 inline links completed!")
