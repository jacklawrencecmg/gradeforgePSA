#!/usr/bin/env python3
"""Manually add specific links to guide files"""

# File: preparing-cards-submission.html
prep_file = "static/guides/preparing-cards-submission.html"
with open(prep_file, 'r', encoding='utf-8') as f:
    content = f.read()

# Link 1: Add link to conditions in Inspection section
old_str1 = '''<section>
        <h2>Inspection Before Packaging</h2>
        <p>Before sending your cards, carefully inspect each one for condition. This is your final chance to catch problems before grading. Check:</p>'''

new_str1 = '''<section>
        <h2>Inspection Before Packaging</h2>
        <p>Before sending your cards, carefully inspect each one for <a href="/guide/understanding-card-conditions">condition</a>. This is your final chance to catch problems before grading. Use our <a href="/calculator">centering calculator</a> to verify centering. Check:</p>'''

if old_str1 in content:
    content = content.replace(old_str1, new_str1)
    print("[+] Added condition and calculator links to preparing-cards")
else:
    print("[-] Could not find inspection section in preparing-cards")

# Link 2: Add link to storage guide in final tips
old_str2 = '''<p>GradeForge's services help you prepare cards accurately and make informed grading decisions.</p>'''
new_str2 = '''<p>See our guide on <a href="/guide/protecting-storing-cards">protecting and storing cards</a> for long-term preservation strategies. GradeForge's services help you prepare cards accurately and make informed grading decisions.</p>'''

if old_str2 in content:
    content = content.replace(old_str2, new_str2)
    print("[+] Added storage guide link to preparing-cards")
else:
    print("[-] Could not find final tips section")

with open(prep_file, 'w', encoding='utf-8') as f:
    f.write(content)

# File: understanding-grading-economics.html
econ_file = "static/guides/understanding-grading-economics.html"
with open(econ_file, 'r', encoding='utf-8') as f:
    content = f.read()

# Link 1: Add link to is-my-card-worth-grading
old_str = '''<h2>Financial Impact of Grading</h2>
        <p>Grading increases card value but comes with costs. The primary question is whether the financial benefit justifies the investment.</p>'''

new_str = '''<h2>Financial Impact of Grading</h2>
        <p>Grading increases card value but comes with costs. The primary question is whether the financial benefit justifies the investment. See our detailed guide on <a href="/guide/is-my-card-worth-grading">whether your card is worth grading</a>.</p>'''

if old_str in content:
    content = content.replace(old_str, new_str)
    print("[+] Added is-my-card-worth-grading link to economics pillar")
else:
    print("[-] Could not find Financial Impact section in economics")

# Link 2: Add link to raw vs graded
old_str2 = '''<h2>Grading Premiums</h2>
        <p>Professional grading creates value premiums—graded cards typically sell for more than raw cards. The premium varies by rarity and grade.</p>'''

new_str2 = '''<h2>Grading Premiums</h2>
        <p>Professional grading creates value premiums—graded cards typically sell for more than raw cards. The premium varies by rarity and grade. See <a href="/guide/raw-vs-graded-values">raw vs. graded card values</a> for detailed premium analysis.</p>'''

if old_str2 in content:
    content = content.replace(old_str2, new_str2)
    print("[+] Added raw-vs-graded link to economics pillar")
else:
    print("[-] Could not find Grading Premiums section")

# Link 3: Add link to gem-mint-10
old_str3 = '''<h3>High Grade Economics</h3>
        <p>PSA 10 cards command exponential premiums. A common card might see 50% premium as PSA 8, but 300%+ as PSA 10.</p>'''

new_str3 = '''<h3>High Grade Economics</h3>
        <p><a href="/guide/gem-mint-10">PSA 10 cards</a> command exponential premiums. A common card might see 50% premium as PSA 8, but 300%+ as PSA 10.</p>'''

if old_str3 in content:
    content = content.replace(old_str3, new_str3)
    print("[+] Added gem-mint-10 link to economics pillar")
else:
    print("[-] Could not find High Grade Economics section")

# Link 4: Add link to popular-card-types
old_str4 = '''<h3>Market Segment Variations</h3>
        <p>Different card types and sports have different economics. Vintage sports cards have different ROI profiles than modern Pokemon cards.</p>'''

new_str4 = '''<h3>Market Segment Variations</h3>
        <p>Different <a href="/guide/popular-card-types">card types</a> and sports have different economics. Vintage sports cards have different ROI profiles than modern Pokemon cards.</p>'''

if old_str4 in content:
    content = content.replace(old_str4, new_str4)
    print("[+] Added popular-card-types link to economics pillar")
else:
    print("[-] Could not find Market Segment Variations section")

with open(econ_file, 'w', encoding='utf-8') as f:
    f.write(content)

print("\nManual link additions complete!")
