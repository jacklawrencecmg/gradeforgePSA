// Photo Quality Validation for GradeForge
// Validates photo quality before submission

class PhotoQualityValidator {
  constructor() {
    this.minResolution = { width: 800, height: 600 };
    this.minBrightness = 60;
    this.maxBrightness = 240;
    this.minContrast = 30;
    this.blurThreshold = 100;
  }

  /**
   * Validate a photo file
   * Returns { valid: boolean, message: string }
   */
  validatePhoto(file, photoType) {
    return new Promise((resolve) => {
      const reader = new FileReader();
      reader.onload = (e) => {
        const img = new Image();
        img.onload = () => {
          const result = this.analyzeImage(img, photoType);
          resolve(result);
        };
        img.onerror = () => {
          resolve({
            valid: false,
            message: 'Unable to process image. Please try a different file.'
          });
        };
        img.src = e.target.result;
      };
      reader.readAsDataURL(file);
    });
  }

  /**
   * Analyze image quality
   */
  analyzeImage(img, photoType) {
    // Check resolution
    if (img.width < this.minResolution.width || img.height < this.minResolution.height) {
      return {
        valid: false,
        message: `Image resolution too low (${img.width}x${img.height}). Use at least 800x600 pixels.`
      };
    }

    // Create canvas for pixel analysis
    const canvas = document.createElement('canvas');
    canvas.width = img.width;
    canvas.height = img.height;
    const ctx = canvas.getContext('2d');
    ctx.drawImage(img, 0, 0);

    // Get image data
    const imageData = ctx.getImageData(0, 0, canvas.width, canvas.height);
    const data = imageData.data;

    // Calculate brightness and contrast
    const { brightness, contrast } = this.calculateBrightnessAndContrast(data);

    // Check brightness
    if (brightness < this.minBrightness) {
      return {
        valid: false,
        message: 'Image is too dark. Move to a brighter area with indirect lighting.'
      };
    }

    if (brightness > this.maxBrightness) {
      return {
        valid: false,
        message: 'Excessive glare detected. Adjust your lighting or camera angle to reduce reflections.'
      };
    }

    // Check contrast
    if (contrast < this.minContrast) {
      return {
        valid: false,
        message: 'Low contrast detected. Ensure the card contrasts with the background.'
      };
    }

    // Check for blur using Laplacian variance
    const blurScore = this.detectBlur(canvas);
    if (blurScore < this.blurThreshold) {
      return {
        valid: false,
        message: 'Image is blurry. Hold your camera steady and ensure sharp focus on the card.'
      };
    }

    // Check for edge cropping (important for corners and full cards)
    if (photoType.includes('corner') || photoType.includes('full')) {
      const edgeCrop = this.detectEdgeCropping(imageData, canvas.width, canvas.height);
      if (edgeCrop > 0.15) {
        return {
          valid: false,
          message: 'Card edge is out of frame. Reposition the camera to capture the entire area.'
        };
      }
    }

    // All checks passed
    return {
      valid: true,
      message: 'Photo quality is good.'
    };
  }

  /**
   * Calculate average brightness and contrast
   */
  calculateBrightnessAndContrast(data) {
    let totalBrightness = 0;
    let count = 0;

    for (let i = 0; i < data.length; i += 4) {
      const r = data[i];
      const g = data[i + 1];
      const b = data[i + 2];
      const brightness = (r + g + b) / 3;
      totalBrightness += brightness;
      count++;
    }

    const avgBrightness = totalBrightness / count;

    // Calculate contrast (standard deviation)
    let sumSquares = 0;
    for (let i = 0; i < data.length; i += 4) {
      const r = data[i];
      const g = data[i + 1];
      const b = data[i + 2];
      const brightness = (r + g + b) / 3;
      sumSquares += Math.pow(brightness - avgBrightness, 2);
    }

    const contrast = Math.sqrt(sumSquares / count);

    return { brightness: avgBrightness, contrast };
  }

  /**
   * Detect blur using Laplacian variance
   */
  detectBlur(canvas) {
    const ctx = canvas.getContext('2d');
    const imageData = ctx.getImageData(0, 0, canvas.width, canvas.height);
    const data = imageData.data;

    // Sample the image (for performance)
    const sampleWidth = Math.min(canvas.width, 200);
    const sampleHeight = Math.min(canvas.height, 200);
    const stepX = Math.floor(canvas.width / sampleWidth);
    const stepY = Math.floor(canvas.height / sampleHeight);

    let laplacianSum = 0;
    let count = 0;

    // Apply Laplacian edge detection
    for (let y = 1; y < sampleHeight - 1; y++) {
      for (let x = 1; x < sampleWidth - 1; x++) {
        const idx = (y * stepY * canvas.width + x * stepX) * 4;
        const center = (data[idx] + data[idx + 1] + data[idx + 2]) / 3;

        // Simplified Laplacian
        let laplacian = Math.abs(center * 8);
        laplacian -= Math.abs((data[idx - canvas.width * 4] + data[idx - 4] +
                              data[idx + 4] + data[idx + canvas.width * 4]) / 4);

        laplacianSum += laplacian * laplacian;
        count++;
      }
    }

    return Math.sqrt(laplacianSum / count);
  }

  /**
   * Detect if card edges are cropped
   */
  detectEdgeCropping(imageData, width, height) {
    const data = imageData.data;
    const edgeSize = Math.min(width, height) * 0.1; // Check 10% edges

    let darkPixels = 0;
    let totalEdgePixels = 0;

    // Check top edge
    for (let x = 0; x < width; x++) {
      for (let y = 0; y < edgeSize; y++) {
        const idx = (y * width + x) * 4;
        const brightness = (data[idx] + data[idx + 1] + data[idx + 2]) / 3;
        if (brightness < 100) darkPixels++;
        totalEdgePixels++;
      }
    }

    // Check right edge
    for (let x = width - edgeSize; x < width; x++) {
      for (let y = 0; y < height; y++) {
        const idx = (y * width + x) * 4;
        const brightness = (data[idx] + data[idx + 1] + data[idx + 2]) / 3;
        if (brightness < 100) darkPixels++;
        totalEdgePixels++;
      }
    }

    // If edges are mostly dark, card is likely cropped
    return darkPixels / totalEdgePixels;
  }
}

// Global validator instance
const photoValidator = new PhotoQualityValidator();

// Enhanced file input handler with quality validation
document.addEventListener('DOMContentLoaded', () => {
  document.querySelectorAll('input[type="file"]').forEach(input => {
    input.addEventListener('change', async (e) => {
      const file = e.target.files[0];
      if (!file) return;

      const uploadArea = input.closest('.upload-area');
      const photoId = input.id;

      // Show validation message
      let validationDiv = uploadArea.querySelector('.quality-validation-message');
      if (!validationDiv) {
        validationDiv = document.createElement('div');
        validationDiv.className = 'quality-validation-message';
        uploadArea.appendChild(validationDiv);
      }

      validationDiv.textContent = 'Checking photo quality...';
      validationDiv.style.display = 'block';
      validationDiv.style.color = '#666666';

      // Validate photo
      const result = await photoValidator.validatePhoto(file, photoId);

      if (!result.valid) {
        validationDiv.textContent = result.message;
        validationDiv.style.color = '#E4573D';
        validationDiv.style.marginTop = '8px';

        // Reset file input
        input.value = '';
        return;
      }

      // Quality check passed
      validationDiv.textContent = '✓ Photo quality approved';
      validationDiv.style.color = '#0FA182';
      validationDiv.style.marginTop = '8px';

      // Continue with normal upload flow
      setTimeout(() => {
        validationDiv.style.display = 'none';
      }, 2000);
    });
  });
});
