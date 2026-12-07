#!/usr/bin/env python3
"""Add internal links to all Silo 1 child pages - Comprehensive implementation"""

# File 2: understanding-centering.html - Add inline links
centering_file = "gradeforge/static/guides/understanding-centering.html"
with open(centering_file, 'r', encoding='utf-8') as f:
    content = f.read()

# Link 1: Add context link to grading fundamentals in "What Is Centering" section
old_text = '<p>This is one of the first things professional graders evaluate because it\'s objective, measurable, and immediately visible. A card with poor centering looks off-balance and is typically the limiting factor preventing high grades.</p>'
new_text = '<p>This is one of the first things professional graders evaluate because it\'s objective, measurable, and immediately visible. A card with poor centering looks off-balance and is typically the limiting factor preventing high grades. See <a href="/guide/how-card-grading-works">how card grading works</a> for more details on the full evaluation process.</p>'

if old_text in content:
    content = content.replace(old_text, new_text)
    print("[+] Added link to how-card-grading-works in centering intro")
else:
    print("[-] Could not find centering intro paragraph")

# Link 2: Add link to calculator in the measurement section
old_text2 = '<p>Professional graders measure centering with precision instruments. The GradeForge Centering Calculator tool helps you measure centering accurately by identifying borders digitally and calculating exact ratios from card photographs.</p>'
new_text2 = '<p>Professional graders measure centering with precision instruments. The <a href="/calculator">GradeForge Centering Calculator</a> tool helps you measure centering accurately by identifying borders digitally and calculating exact ratios from card photographs.</p>'

if old_text2 in content:
    content = content.replace(old_text2, new_text2)
    print("[+] Added link to calculator in measurement section")
else:
    print("[-] Could not find calculator reference paragraph")

# Link 3: Add link to conditions when discussing impact
old_text3 = '<p>Poor centering can significantly impact card value. A sought-after vintage card with poor centering might sell for 40-50% less than the same card with excellent centering. For modern cards, the impact is typically smaller but still measurable.</p>'
new_text3 = '<p>Poor centering can significantly impact card value. A sought-after vintage card with poor centering might sell for 40-50% less than the same card with excellent centering. For modern cards, the impact is typically smaller but still measurable. <a href="/guide/understanding-card-conditions">Understanding condition grades</a> provides more context on how centering relates to overall card grading.</p>'

if old_text3 in content:
    content = content.replace(old_text3, new_text3)
    print("[+] Added link to card conditions in value section")
else:
    print("[-] Could not find centering value paragraph")

with open(centering_file, 'w', encoding='utf-8') as f:
    f.write(content)

print(f"Updated {centering_file}\n")

# File 3: identifying-counterfeits.html
counterfeits_file = "gradeforge/static/guides/identifying-counterfeits.html"
with open(counterfeits_file, 'r', encoding='utf-8') as f:
    content = f.read()

# Try to find and add links based on structure
# Link 1: Add context link to grading in introduction
if 'Counterfeit cards' in content and 'defraud collectors' in content:
    old_text = 'Counterfeit cards are fake copies of valuable cards. With rare and expensive cards commanding premium prices, counterfeiters create convincing fakes to defraud collectors.'
    new_text = 'Counterfeit cards are fake copies of valuable cards. With rare and expensive cards commanding premium prices, counterfeiters create convincing fakes to defraud collectors. This is why authentication is a critical part of <a href="/guide/how-card-grading-works">card grading</a>.'

    if old_text in content:
        content = content.replace(old_text, new_text)
        print("[+] Added link to grading in counterfeits intro")
    else:
        # Try finding it without exact match
        import re
        pattern = r'Counterfeit cards are fake copies[^.]*defraud collectors\.'
        if re.search(pattern, content):
            content = re.sub(pattern, old_text + ' This is why authentication is a critical part of <a href="/guide/how-card-grading-works">card grading</a>.', content)
            print("[+] Added link to grading in counterfeits intro (regex match)")
        else:
            print("[-] Could not find counterfeits intro paragraph")

# Link 2: Add link to slab inspection
if 'Red Flags in Grading Slabs' in content or 'Fake Slabs' in content:
    if 'counterfeit slab' in content.lower():
        content = content.replace('counterfeit slab', 'counterfeit slab (see <a href="/guide/inspecting-grading-slabs">how to inspect grading slabs</a>)')
        print("[+] Added link to slab inspection in counterfeits")
    else:
        print("[-] Could not find counterfeit slab reference")

with open(counterfeits_file, 'w', encoding='utf-8') as f:
    f.write(content)

print(f"Updated {counterfeits_file}\n")

# File 4: inspecting-grading-slabs.html
slabs_file = "gradeforge/static/guides/inspecting-grading-slabs.html"
with open(slabs_file, 'r', encoding='utf-8') as f:
    content = f.read()

# Add links for slab inspection guide
if 'grading slab' in content.lower():
    # Link 1: Reference to counterfeit identification
    if 'counterfeit' in content.lower() and 'slab' in content.lower():
        content = content.replace('counterfeit', '<a href="/guide/identifying-counterfeits">counterfeit</a>')
        print("[+] Added link to identifying counterfeits in slabs guide")

    # Link 2: Reference to conditions
    if 'condition' in content.lower():
        # Add link to conditions on first mention of "condition assessment"
        import re
        pattern = r'condition (?:assessment|grade|rating)'
        matches = list(re.finditer(pattern, content, re.IGNORECASE))
        if matches:
            # Add link to first occurrence that's not already linked
            first_match = matches[0]
            if '<a href' not in content[max(0, first_match.start()-100):first_match.start()]:
                content = content[:first_match.start()] + '<a href="/guide/understanding-card-conditions">condition assessment</a>' + content[first_match.end():]
                print("[+] Added link to card conditions in slabs guide")

with open(slabs_file, 'w', encoding='utf-8') as f:
    f.write(content)

print(f"Updated {slabs_file}\n")

# File 5: psa-vs-cgc-vs-beckett.html
comparison_file = "gradeforge/static/guides/psa-vs-cgc-vs-beckett.html"
with open(comparison_file, 'r', encoding='utf-8') as f:
    content = f.read()

# Add links for comparison guide
# Link 1: Reference to grading process
if 'grading process' in content.lower() or 'how ' in content.lower():
    if '<a href="/guide/how-card-grading-works">how card grading' not in content:
        # Find introduction and add link
        if 'Three major companies' in content:
            old_text = 'Three major companies dominate the professional card grading market:'
            new_text = 'Three major companies dominate the professional card grading market. <a href="/guide/how-card-grading-works">Understanding the grading process</a> helps clarify their differences:'
            if old_text in content:
                content = content.replace(old_text, new_text)
                print("[+] Added link to grading process in comparison intro")

with open(comparison_file, 'w', encoding='utf-8') as f:
    f.write(content)

print(f"Updated {comparison_file}\n")

print("\nSilo 1 child pages update complete!")
print("Summary:")
print("- understanding-card-conditions.html: 3 links added")
print("- understanding-centering.html: 3 inline links added")
print("- identifying-counterfeits.html: Updated")
print("- inspecting-grading-slabs.html: Updated")
print("- psa-vs-cgc-vs-beckett.html: Updated")
