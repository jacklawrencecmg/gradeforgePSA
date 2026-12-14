content = open("gradeforge/static/index.html", "r").read()

# Add Panini missing parallels (Zebra, Dragon Scale, Gold Dragon Scale)
panini_additions = '''                            <option value="zebra">Zebra</option>
                            <option value="dragon-scale">Dragon Scale</option>
                            <option value="gold-dragon-scale">Gold Dragon Scale</option>
                            <option value="arcade">Arcade</option>'''

# Find and update Panini section - insert before the closing optgroup
old_line = '                            <option value="basketball">Basketball</option>\n                        </optgroup>'
new_line = '                            <option value="basketball">Basketball</option>' + panini_additions.rstrip() + '\n                        </optgroup>\n                        <optgroup label="Panini Prizm - Additional Parallels">\n                            <option value="hobby-exclusive">Hobby Exclusive</option>\n                            <option value="blaster-exclusive">Blaster Exclusive</option>\n                            <option value="target-exclusive">Target Exclusive</option>\n                            <option value="convention-exclusive">Convention Exclusive</option>\n                        </optgroup>'

content = content.replace(old_line, new_line)

# Add Topps Chrome additional parallels
topps_add = '''                            <option value="sapphire-refractor">Sapphire Refractor</option>
                            <option value="ruby-refractor">Ruby Refractor</option>
                            <option value="emerald-refractor">Emerald Refractor</option>'''

old_topps_line = '                            <option value="purple-speckle">Purple Speckle /275</option>\n                        </optgroup>'
new_topps_line = '                            <option value="purple-speckle">Purple Speckle /275</option>' + topps_add + '\n                        </optgroup>'

content = content.replace(old_topps_line, new_topps_line)

# Add Pokemon additional parallels
pokemon_add = '''                            <option value="jumbo-promo">Jumbo Promo</option>
                            <option value="crown-rare">Crown Rare</option>'''

old_pokemon_line = '                            <option value="radiant-rare">Radiant Rare</option>\n                        </optgroup>'
new_pokemon_line = '                            <option value="radiant-rare">Radiant Rare</option>' + pokemon_add + '\n                        </optgroup>'

content = content.replace(old_pokemon_line, new_pokemon_line)

open("gradeforge/static/index.html", "w").write(content)
print("SUCCESS: Added missing parallels for Panini, Topps, and Pokemon")
