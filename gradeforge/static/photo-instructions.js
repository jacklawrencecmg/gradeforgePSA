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

// SVG generation functions
function createFullCardSVG() {
  return `<svg viewBox="0 0 120 180" width="80" height="120" xmlns="http://www.w3.org/2000/svg">
    <rect x="10" y="10" width="100" height="160" fill="#F5F7FA" stroke="#0E121C" stroke-width="2" rx="4"/>
    <text x="60" y="95" text-anchor="middle" font-size="12" fill="#0FA182" font-weight="bold">Card</text>
  </svg>`;
}

function createCornerSVG(corner) {
  const corners = {
    tl: { x1: 10, y1: 10, x2: 35, y2: 35, label: 'TL' },
    tr: { x1: 85, y1: 10, x2: 110, y2: 35, label: 'TR' },
    bl: { x1: 10, y1: 145, x2: 35, y2: 170, label: 'BL' },
    br: { x1: 85, y1: 145, x2: 110, y2: 170, label: 'BR' }
  };
  const c = corners[corner];
  return `<svg viewBox="0 0 120 180" width="80" height="120" xmlns="http://www.w3.org/2000/svg">
    <rect x="10" y="10" width="100" height="160" fill="#F5F7FA" stroke="#0E121C" stroke-width="2" rx="4"/>
    <rect x="${c.x1}" y="${c.y1}" width="${c.x2-c.x1}" height="${c.y2-c.y1}" fill="#0FA182" stroke="#0FA182" stroke-width="2" rx="2" opacity="0.6"/>
    <circle cx="${(c.x1+c.x2)/2}" cy="${(c.y1+c.y2)/2}" r="3" fill="#0FA182"/>
  </svg>`;
}

function createEdgeSVG(edge) {
  const edges = {
    top: { x1: 10, y1: 10, x2: 110, y2: 20 },
    right: { x1: 100, y1: 10, x2: 110, y2: 170 },
    bottom: { x1: 10, y1: 160, x2: 110, y2: 170 },
    left: { x1: 10, y1: 10, x2: 20, y2: 170 }
  };
  const e = edges[edge];
  return `<svg viewBox="0 0 120 180" width="80" height="120" xmlns="http://www.w3.org/2000/svg">
    <rect x="10" y="10" width="100" height="160" fill="#F5F7FA" stroke="#0E121C" stroke-width="2" rx="4"/>
    <rect x="${e.x1}" y="${e.y1}" width="${e.x2-e.x1}" height="${e.y2-e.y1}" fill="#0FA182" stroke="#0FA182" stroke-width="1.5" opacity="0.6"/>
  </svg>`;
}

function createAngledSVG(direction) {
  const side = direction === 'angled_1' ? 'left' : 'right';
  const arrowX = side === 'left' ? '25' : '95';
  const arrowDir = side === 'left' ? '→' : '←';
  return `<svg viewBox="0 0 120 180" width="80" height="120" xmlns="http://www.w3.org/2000/svg">
    <defs><filter id="shadow"><feGaussianBlur in="SourceGraphic" stdDeviation="2"/></filter></defs>
    <g transform="skewY(-15)" filter="url(#shadow)">
      <rect x="20" y="30" width="80" height="120" fill="#F5F7FA" stroke="#0E121C" stroke-width="2" rx="4"/>
    </g>
    <text x="${arrowX}" y="60" text-anchor="middle" font-size="20" fill="#0FA182" font-weight="bold">${arrowDir}</text>
    <text x="${arrowX}" y="135" text-anchor="middle" font-size="10" fill="#0FA182" font-weight="bold">45°</text>
  </svg>`;
}

function createDetailSVG() {
  return `<svg viewBox="0 0 120 180" width="80" height="120" xmlns="http://www.w3.org/2000/svg">
    <rect x="10" y="10" width="100" height="160" fill="#F5F7FA" stroke="#0E121C" stroke-width="2" rx="4"/>
    <circle cx="30" cy="40" r="2" fill="#0FA182" opacity="0.8"/>
    <circle cx="50" cy="60" r="2" fill="#0FA182" opacity="0.8"/>
    <circle cx="70" cy="45" r="2" fill="#0FA182" opacity="0.8"/>
    <circle cx="85" cy="75" r="2" fill="#0FA182" opacity="0.8"/>
    <circle cx="45" cy="100" r="2" fill="#0FA182" opacity="0.8"/>
    <circle cx="75" cy="120" r="2" fill="#0FA182" opacity="0.8"/>
    <circle cx="35" cy="140" r="2" fill="#0FA182" opacity="0.8"/>
    <text x="60" y="165" text-anchor="middle" font-size="10" fill="#0FA182" font-weight="bold">Detail</text>
  </svg>`;
}

// Get SVG for a photo type
function getSVGForPhoto(id) {
  if (id.includes('full')) return createFullCardSVG();
  if (id.includes('corner_tl')) return createCornerSVG('tl');
  if (id.includes('corner_tr')) return createCornerSVG('tr');
  if (id.includes('corner_bl')) return createCornerSVG('bl');
  if (id.includes('corner_br')) return createCornerSVG('br');
  if (id.includes('edge_top')) return createEdgeSVG('top');
  if (id.includes('edge_right')) return createEdgeSVG('right');
  if (id.includes('edge_bottom')) return createEdgeSVG('bottom');
  if (id.includes('edge_left')) return createEdgeSVG('left');
  if (id.includes('angled')) return createAngledSVG(id);
  if (id.includes('detail')) return createDetailSVG();
  return createFullCardSVG();
}

// Inject instructions and illustrations into upload areas
document.addEventListener('DOMContentLoaded', () => {
  Object.entries(photoInstructions).forEach(([id, instruction]) => {
    const input = document.getElementById(id);
    if (input) {
      const uploadArea = input.closest('.upload-area');
      if (uploadArea) {
        // Create SVG illustration
        const illustrationDiv = document.createElement('div');
        illustrationDiv.className = 'photo-illustration';
        illustrationDiv.innerHTML = getSVGForPhoto(id);
        illustrationDiv.style.pointerEvents = 'none';
        illustrationDiv.style.marginBottom = '8px';
        uploadArea.appendChild(illustrationDiv);

        // Create instruction div
        const instructionDiv = document.createElement('div');
        instructionDiv.className = 'photo-capture-instruction';
        instructionDiv.textContent = instruction;
        uploadArea.appendChild(instructionDiv);
      }
    }
  });
});
