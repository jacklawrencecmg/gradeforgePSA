#!/usr/bin/env python3
import sys

with open('gradeforge/static/index.html', 'r', encoding='utf-8') as f:
    content = f.read()

new_analyze_section = '''<section id="tab-analyze">
  <!-- Page Introduction -->
  <div class="analyze-intro">
    <div class="container">
      <span class="eyebrow">AI-POWERED PRE-GRADING</span>
      <h1 class="page-heading">Analyze your card</h1>
      <p class="page-subheading">Discover your card's potential grade with intelligent centering, corner, edge and surface analysis.</p>
    </div>
  </div>

  <!-- Main Analysis Container -->
  <div class="analyze-main">
    <!-- Photo Guide -->
    <div class="analyze-section">
      <div class="card">
        <h3 style="margin-top: 0;">Photography Instructions</h3>
        <p><strong>Distance:</strong> Hold phone 1-2 inches (2-5 cm) from card</p>
        <p><strong>Lighting:</strong> Use natural light or diffuse lighting</p>
        <p><strong>Angle:</strong> Photograph straight-on</p>
        <p><strong>Background:</strong> Plain contrasting background</p>
        <p><strong>Multiple angles:</strong> Take 2+ photos with different lighting</p>
      </div>
    </div>

    <!-- Analysis Form -->
    <form id="form" class="analyze-section">
      <!-- Front Photos -->
      <div class="analyze-section">
        <h2 class="section-title">Front Photos</h2>

        <div class="photo-upload-grid">
          <div class="photo-slot">
            <label class="photo-label photo-required">Full Front</label>
            <div class="upload-area" onclick="this.querySelector('input').click()">
              <div class="upload-icon">📷</div>
              <div class="upload-text">Drop or click to upload</div>
              <div class="upload-hint">JPG, PNG up to 20MB</div>
              <input type="file" name="front_full" accept="image/*" required>
            </div>
          </div>

          <div class="photo-slot">
            <label class="photo-label photo-required">Closeup</label>
            <div class="upload-area" onclick="this.querySelector('input').click()">
              <div class="upload-icon">🔍</div>
              <div class="upload-text">Drop or click to upload</div>
              <div class="upload-hint">Focus on surface</div>
              <input type="file" name="front_closeup" accept="image/*" required>
            </div>
          </div>
        </div>

        <label class="section-label">Corner Closeups (Required)</label>
        <div class="grid-4">
          <div class="photo-slot">
            <label class="photo-label photo-required">Top-Left</label>
            <div class="upload-area" onclick="this.querySelector('input').click()">
              <div class="upload-icon">📐</div>
              <input type="file" name="front_corner_tl" accept="image/*" required>
            </div>
          </div>
          <div class="photo-slot">
            <label class="photo-label photo-required">Top-Right</label>
            <div class="upload-area" onclick="this.querySelector('input').click()">
              <div class="upload-icon">📐</div>
              <input type="file" name="front_corner_tr" accept="image/*" required>
            </div>
          </div>
          <div class="photo-slot">
            <label class="photo-label photo-required">Bottom-Left</label>
            <div class="upload-area" onclick="this.querySelector('input').click()">
              <div class="upload-icon">📐</div>
              <input type="file" name="front_corner_bl" accept="image/*" required>
            </div>
          </div>
          <div class="photo-slot">
            <label class="photo-label photo-required">Bottom-Right</label>
            <div class="upload-area" onclick="this.querySelector('input').click()">
              <div class="upload-icon">📐</div>
              <input type="file" name="front_corner_br" accept="image/*" required>
            </div>
          </div>
        </div>

        <label class="section-label" style="margin-top: var(--spacing-lg);">Edge Photos (Optional)</label>
        <div class="grid-4">
          <div class="photo-slot">
            <label class="photo-label photo-optional">Top</label>
            <div class="upload-area" onclick="this.querySelector('input').click()">
              <input type="file" name="front_edge_top" accept="image/*">
            </div>
          </div>
          <div class="photo-slot">
            <label class="photo-label photo-optional">Right</label>
            <div class="upload-area" onclick="this.querySelector('input').click()">
              <input type="file" name="front_edge_right" accept="image/*">
            </div>
          </div>
          <div class="photo-slot">
            <label class="photo-label photo-optional">Bottom</label>
            <div class="upload-area" onclick="this.querySelector('input').click()">
              <input type="file" name="front_edge_bottom" accept="image/*">
            </div>
          </div>
          <div class="photo-slot">
            <label class="photo-label photo-optional">Left</label>
            <div class="upload-area" onclick="this.querySelector('input').click()">
              <input type="file" name="front_edge_left" accept="image/*">
            </div>
          </div>
        </div>
      </div>

      <!-- Back Photos -->
      <div class="analyze-section" style="margin-top: var(--spacing-2xl);">
        <h2 class="section-title">Back Photos</h2>

        <div class="photo-upload-grid">
          <div class="photo-slot">
            <label class="photo-label photo-required">Full Back</label>
            <div class="upload-area" onclick="this.querySelector('input').click()">
              <div class="upload-icon">📷</div>
              <div class="upload-text">Drop or click to upload</div>
              <div class="upload-hint">JPG, PNG up to 20MB</div>
              <input type="file" name="back_full" accept="image/*" required>
            </div>
          </div>

          <div class="photo-slot">
            <label class="photo-label photo-required">Closeup</label>
            <div class="upload-area" onclick="this.querySelector('input').click()">
              <div class="upload-icon">🔍</div>
              <div class="upload-text">Drop or click to upload</div>
              <div class="upload-hint">Focus on surface</div>
              <input type="file" name="back_closeup" accept="image/*" required>
            </div>
          </div>
        </div>

        <label class="section-label">Corner Closeups (Required)</label>
        <div class="grid-4">
          <div class="photo-slot">
            <label class="photo-label photo-required">Top-Left</label>
            <div class="upload-area" onclick="this.querySelector('input').click()">
              <div class="upload-icon">📐</div>
              <input type="file" name="back_corner_tl" accept="image/*" required>
            </div>
          </div>
          <div class="photo-slot">
            <label class="photo-label photo-required">Top-Right</label>
            <div class="upload-area" onclick="this.querySelector('input').click()">
              <div class="upload-icon">📐</div>
              <input type="file" name="back_corner_tr" accept="image/*" required>
            </div>
          </div>
          <div class="photo-slot">
            <label class="photo-label photo-required">Bottom-Left</label>
            <div class="upload-area" onclick="this.querySelector('input').click()">
              <div class="upload-icon">📐</div>
              <input type="file" name="back_corner_bl" accept="image/*" required>
            </div>
          </div>
          <div class="photo-slot">
            <label class="photo-label photo-required">Bottom-Right</label>
            <div class="upload-area" onclick="this.querySelector('input').click()">
              <div class="upload-icon">📐</div>
              <input type="file" name="back_corner_br" accept="image/*" required>
            </div>
          </div>
        </div>

        <label class="section-label" style="margin-top: var(--spacing-lg);">Edge Photos (Optional)</label>
        <div class="grid-4">
          <div class="photo-slot">
            <label class="photo-label photo-optional">Top</label>
            <div class="upload-area" onclick="this.querySelector('input').click()">
              <input type="file" name="back_edge_top" accept="image/*">
            </div>
          </div>
          <div class="photo-slot">
            <label class="photo-label photo-optional">Right</label>
            <div class="upload-area" onclick="this.querySelector('input').click()">
              <input type="file" name="back_edge_right" accept="image/*">
            </div>
          </div>
          <div class="photo-slot">
            <label class="photo-label photo-optional">Bottom</label>
            <div class="upload-area" onclick="this.querySelector('input').click()">
              <input type="file" name="back_edge_bottom" accept="image/*">
            </div>
          </div>
          <div class="photo-slot">
            <label class="photo-label photo-optional">Left</label>
            <div class="upload-area" onclick="this.querySelector('input').click()">
              <input type="file" name="back_edge_left" accept="image/*">
            </div>
          </div>
        </div>
      </div>

      <!-- Additional Photos -->
      <div class="analyze-section" style="margin-top: var(--spacing-2xl);">
        <h2 class="section-title">Additional Photos</h2>

        <div class="grid-3">
          <div class="photo-slot">
            <label class="photo-label photo-optional">Angled 1</label>
            <div class="upload-area" onclick="this.querySelector('input').click()">
              <div class="upload-icon">📸</div>
              <input type="file" name="angled_1" accept="image/*">
            </div>
          </div>
          <div class="photo-slot">
            <label class="photo-label photo-optional">Angled 2</label>
            <div class="upload-area" onclick="this.querySelector('input').click()">
              <div class="upload-icon">📸</div>
              <input type="file" name="angled_2" accept="image/*">
            </div>
          </div>
          <div class="photo-slot">
            <label class="photo-label photo-optional">Detail</label>
            <div class="upload-area" onclick="this.querySelector('input').click()">
              <div class="upload-icon">🔬</div>
              <input type="file" name="detail" accept="image/*">
            </div>
          </div>
        </div>
      </div>

      <!-- Card Info -->
      <div class="analyze-section" style="margin-top: var(--spacing-2xl);">
        <div class="grid-2">
          <div>
            <label>Card Finish</label>
            <select name="finish">
              <option value="unknown">Not sure / other</option>
              <option value="standard">Standard cardboard</option>
              <option value="chrome">Chrome</option>
              <option value="refractor">Refractor</option>
              <option value="foil_holo">Foil / holo</option>
              <option value="matte">Matte</option>
            </select>
          </div>
          <div>
            <label>Card Label</label>
            <input type="text" name="label" maxlength="120" placeholder="e.g. 2023 Charizard ex #223">
          </div>
        </div>
      </div>

      <!-- Submit Button -->
      <div class="analyze-section" style="margin-top: var(--spacing-2xl); text-align: center;">
        <button class="btn btn-primary btn-lg" id="go" type="submit">Analyze Card</button>
        <span id="status" class="text-muted" style="display: block; margin-top: var(--spacing-md);"></span>
      </div>
    </form>

    <!-- Results Section -->
    <div id="result" style="margin-top: var(--spacing-2xl);"></div>
  </div>
</section>'''

start = content.find('<section id="tab-analyze">')
end = content.find('<section id="tab-admin"')

if start != -1 and end != -1:
    content = content[:start] + new_analyze_section + '\n\n  ' + content[end:]

    with open('gradeforge/static/index.html', 'w', encoding='utf-8') as f:
        f.write(content)

    print("Successfully restructured Analyze page")
else:
    print("ERROR: Could not find section markers")
    sys.exit(1)
