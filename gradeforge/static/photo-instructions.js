// Photo-specific capture instructions and SVG illustrations for GradeForge
const photoInstructions = {
  front_full: "Photograph the entire front of the card directly overhead, ensuring all four corners and borders are visible.",
  front_closeup: "Photograph the entire front of the card in close-up detail.",
  front_corner_tl: "Capture a sharp close-up of the top-left corner, showing the tip and adjoining edges.",
  front_corner_tr: "Capture a sharp close-up of the top-right corner, showing the tip and adjoining edges.",
  front_corner_bl: "Capture a sharp close-up of the bottom-left corner, showing the tip and adjoining edges.",
  front_corner_br: "Capture a sharp close-up of the bottom-right corner, showing the tip and adjoining edges.",
  front_edge_top: "Capture the entire top edge from corner to corner, showing any chipping, wear or roughness.",
  front_edge_right: "Capture the entire right edge from corner to corner, keeping the edge in sharp focus.",
  front_edge_bottom: "Capture the entire bottom edge from corner to corner, showing any chipping, wear or roughness.",
  front_edge_left: "Capture the entire left edge from corner to corner, keeping the edge in sharp focus.",
  back_full: "Photograph the entire back of the card directly overhead, ensuring all four corners and borders are visible.",
  back_closeup: "Photograph the entire back of the card in close-up detail.",
  back_corner_tl: "Capture the back top-left corner, ensuring any whitening, fraying or damage is visible.",
  back_corner_tr: "Capture the back top-right corner, ensuring any whitening, fraying or damage is visible.",
  back_corner_bl: "Capture the back bottom-left corner, ensuring any whitening, fraying or damage is visible.",
  back_corner_br: "Capture the back bottom-right corner, ensuring any whitening, fraying or damage is visible.",
  back_edge_top: "Capture the entire back top edge, ensuring whitening, chipping and imperfections are visible.",
  back_edge_right: "Capture the entire back right edge, keeping all edge details in sharp focus.",
  back_edge_bottom: "Capture the entire back bottom edge, ensuring whitening, chipping and imperfections are visible.",
  back_edge_left: "Capture the entire back left edge, keeping all edge details in sharp focus.",
  angled_1: "Photograph the front at approximately a 45° angle with light coming from the left to reveal surface imperfections.",
  angled_2: "Photograph the back at approximately a 45° angle with light coming from the right to reveal additional surface damage.",
  detail: "Capture a detailed, sharply focused photograph of the card surface, highlighting any visible imperfections."
};

// SVG generation functions (kept minimal for performance)
function getSVGForPhoto(id) {
  if (id.includes('full')) {
    return `<svg viewBox="0 0 60 90" width="60" height="90" xmlns="http://www.w3.org/2000/svg"><rect x="5" y="5" width="50" height="80" fill="none" stroke="#0FA182" stroke-width="2" rx="2"/></svg>`;
  }
  if (id.includes('corner_tl')) return `<svg viewBox="0 0 60 90" width="60" height="90" xmlns="http://www.w3.org/2000/svg"><rect x="5" y="5" width="50" height="80" fill="none" stroke="#0E121C" stroke-width="1.5"/><rect x="5" y="5" width="20" height="20" fill="#0FA182" opacity="0.3" stroke="#0FA182" stroke-width="1.5"/></svg>`;
  if (id.includes('corner_tr')) return `<svg viewBox="0 0 60 90" width="60" height="90" xmlns="http://www.w3.org/2000/svg"><rect x="5" y="5" width="50" height="80" fill="none" stroke="#0E121C" stroke-width="1.5"/><rect x="35" y="5" width="20" height="20" fill="#0FA182" opacity="0.3" stroke="#0FA182" stroke-width="1.5"/></svg>`;
  if (id.includes('corner_bl')) return `<svg viewBox="0 0 60 90" width="60" height="90" xmlns="http://www.w3.org/2000/svg"><rect x="5" y="5" width="50" height="80" fill="none" stroke="#0E121C" stroke-width="1.5"/><rect x="5" y="65" width="20" height="20" fill="#0FA182" opacity="0.3" stroke="#0FA182" stroke-width="1.5"/></svg>`;
  if (id.includes('corner_br')) return `<svg viewBox="0 0 60 90" width="60" height="90" xmlns="http://www.w3.org/2000/svg"><rect x="5" y="5" width="50" height="80" fill="none" stroke="#0E121C" stroke-width="1.5"/><rect x="35" y="65" width="20" height="20" fill="#0FA182" opacity="0.3" stroke="#0FA182" stroke-width="1.5"/></svg>`;
  if (id.includes('edge_top')) return `<svg viewBox="0 0 60 90" width="60" height="90" xmlns="http://www.w3.org/2000/svg"><rect x="5" y="5" width="50" height="80" fill="none" stroke="#0E121C" stroke-width="1.5"/><rect x="5" y="5" width="50" height="8" fill="#0FA182" opacity="0.3" stroke="#0FA182" stroke-width="1"/></svg>`;
  if (id.includes('edge_right')) return `<svg viewBox="0 0 60 90" width="60" height="90" xmlns="http://www.w3.org/2000/svg"><rect x="5" y="5" width="50" height="80" fill="none" stroke="#0E121C" stroke-width="1.5"/><rect x="52" y="5" width="8" height="80" fill="#0FA182" opacity="0.3" stroke="#0FA182" stroke-width="1"/></svg>`;
  if (id.includes('edge_bottom')) return `<svg viewBox="0 0 60 90" width="60" height="90" xmlns="http://www.w3.org/2000/svg"><rect x="5" y="5" width="50" height="80" fill="none" stroke="#0E121C" stroke-width="1.5"/><rect x="5" y="77" width="50" height="8" fill="#0FA182" opacity="0.3" stroke="#0FA182" stroke-width="1"/></svg>`;
  if (id.includes('edge_left')) return `<svg viewBox="0 0 60 90" width="60" height="90" xmlns="http://www.w3.org/2000/svg"><rect x="5" y="5" width="50" height="80" fill="none" stroke="#0E121C" stroke-width="1.5"/><rect x="5" y="5" width="8" height="80" fill="#0FA182" opacity="0.3" stroke="#0FA182" stroke-width="1"/></svg>`;
  if (id.includes('angled')) return `<svg viewBox="0 0 60 90" width="60" height="90" xmlns="http://www.w3.org/2000/svg"><g transform="skewY(-10)"><rect x="8" y="15" width="44" height="60" fill="none" stroke="#0FA182" stroke-width="2"/></g></svg>`;
  if (id.includes('detail')) return `<svg viewBox="0 0 60 90" width="60" height="90" xmlns="http://www.w3.org/2000/svg"><rect x="5" y="5" width="50" height="80" fill="none" stroke="#0E121C" stroke-width="1.5"/><circle cx="20" cy="30" r="1.5" fill="#0FA182"/><circle cx="35" cy="45" r="1.5" fill="#0FA182"/><circle cx="45" cy="60" r="1.5" fill="#0FA182"/></svg>`;
  return '';
}

// Inject instructions and illustrations into upload areas
document.addEventListener('DOMContentLoaded', () => {
  Object.entries(photoInstructions).forEach(([id, instruction]) => {
    const input = document.getElementById(id);
    if (input) {
      const uploadArea = input.closest('.upload-area');
      const photoGrid = uploadArea?.closest('.photo-grid');

      if (uploadArea && photoGrid) {
        // Create guide container that appears below upload area
        const guideContainer = document.createElement('div');
        guideContainer.className = 'photo-guide-container';
        guideContainer.style.gridColumn = 'span 1';

        // Add illustration
        const illustration = document.createElement('div');
        illustration.className = 'photo-guide-illustration';
        illustration.innerHTML = getSVGForPhoto(id);
        guideContainer.appendChild(illustration);

        // Add instruction text
        const instructionText = document.createElement('div');
        instructionText.className = 'photo-guide-text';
        instructionText.textContent = instruction;
        guideContainer.appendChild(instructionText);

        // Insert after the upload area
        uploadArea.parentNode.insertBefore(guideContainer, uploadArea.nextSibling);
      }
    }
  });
});
