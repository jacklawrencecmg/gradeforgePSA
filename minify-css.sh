#!/bin/bash

echo "======================================================================="
echo "PHASE 15: CSS MINIFICATION"
echo "======================================================================="
echo

# Function to minify CSS
minify_file() {
  local input=$1
  local output=$2
  
  if [ ! -f "$input" ]; then
    echo "[-] $input: NOT FOUND"
    return
  fi

  # Read file and minify
  cat "$input" | \
    sed 's|/\*[^*]*\*\+\([^/*][^*]*\*\+\)*/||g' | \
    tr '\n' ' ' | \
    sed 's/  */ /g' | \
    sed 's/ *{ /{/g' | \
    sed 's/ *} /}/g' | \
    sed 's/ *: /:/g' | \
    sed 's/ *; /;/g' | \
    sed 's/ *, /,/g' | \
    sed 's/;}/}/g' > "$output"

  local orig_size=$(wc -c < "$input")
  local min_size=$(wc -c < "$output")
  local reduction=$(( (orig_size - min_size) * 100 / orig_size ))

  echo "[+] $(basename $input)"
  echo "    Original: $orig_size bytes"
  echo "    Minified: $min_size bytes"
  echo "    Reduction: $reduction%"
  echo
}

# Minify CSS files
minify_file "gradeforge/static/design-tokens.css" "gradeforge/static/design-tokens.min.css"
minify_file "gradeforge/static/components.css" "gradeforge/static/components.min.css"

echo "======================================================================="
echo "MINIFICATION COMPLETE"
echo "======================================================================="
echo
echo "Generated files:"
ls -lh gradeforge/static/*.min.css 2>/dev/null || echo "  (No .min.css files yet)"
echo
echo "Next steps:"
echo "  1. Test minified CSS in browser"
echo "  2. Verify all styles working"
echo "  3. Update index.html to reference .min.css"
echo "  4. Deploy to production"
echo "======================================================================="
