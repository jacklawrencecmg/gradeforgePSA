// Photo-specific capture instructions for GradeForge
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

// Inject instructions into upload areas
document.addEventListener('DOMContentLoaded', () => {
  Object.entries(photoInstructions).forEach(([id, instruction]) => {
    const input = document.getElementById(id);
    if (input) {
      const uploadArea = input.closest('.upload-area');
      if (uploadArea) {
        // Create instruction div if it doesn't exist
        let instructionDiv = uploadArea.querySelector('.photo-capture-instruction');
        if (!instructionDiv) {
          instructionDiv = document.createElement('div');
          instructionDiv.className = 'photo-capture-instruction';
          instructionDiv.textContent = instruction;
          uploadArea.appendChild(instructionDiv);
        }
      }
    }
  });
});
