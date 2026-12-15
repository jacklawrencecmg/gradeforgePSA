/**
 * Photo Quality Validator - Real-time photo validation with personalized feedback
 * Integrates with backend validator to show quality status, issues, and corrections
 */

class PhotoQualityValidator {
    constructor() {
        this.validationCache = new Map();
        this.photoElements = new Map();
        this.photoValidationStates = new Map();
    }

    /**
     * Validate a photo file and show real-time feedback
     */
    async validatePhotoFile(file, photoType) {
        const photoId = `${photoType}_${Date.now()}`;

        // Show "Checking Quality" status
        this.updatePhotoStatus(photoId, 'checking', 0, 'Checking Quality...');

        const formData = new FormData();
        formData.append('photo', file);
        formData.append('photo_type', photoType);

        try {
            const response = await fetch('/api/photo/validate', {
                method: 'POST',
                body: formData,
            });

            if (!response.ok) {
                const error = await response.json();
                this.updatePhotoStatus(photoId, 'rejected', 0, 'Validation Failed', [error.detail?.message || 'Unknown error']);
                return { valid: false, status: 'rejected', photoId };
            }

            const result = await response.json();
            this.validationCache.set(photoId, result);

            // Update UI with validation result
            this.updatePhotoStatus(
                photoId,
                result.status,
                result.quality_score,
                this.getStatusLabel(result.status),
                result.issues,
                result.corrections
            );

            return { valid: result.valid, status: result.status, ...result, photoId };
        } catch (error) {
            console.error('Photo validation error:', error);
            this.updatePhotoStatus(photoId, 'rejected', 0, 'Validation Error', [error.message]);
            return { valid: false, status: 'rejected', photoId };
        }
    }

    /**
     * Update photo validation status in UI
     */
    updatePhotoStatus(photoId, status, score, label, issues = [], corrections = []) {
        const statusElement = document.querySelector(`[data-photo-id="${photoId}"] .photo-status`);
        if (!statusElement) return;

        const statusConfig = {
            'awaiting': { color: '#6B7280', icon: '⏳' },
            'checking': { color: '#3B82F6', icon: '🔍' },
            'approved': { color: '#10B981', icon: '✓' },
            'needs_improvement': { color: '#F59E0B', icon: '⚠' },
            'rejected': { color: '#EF4444', icon: '✕' },
        };

        const config = statusConfig[status] || statusConfig.awaiting;

        statusElement.innerHTML = `
            <div class="photo-validation-badge" style="background-color: ${config.color}">
                <span class="status-icon">${config.icon}</span>
                <span class="status-label">${label}</span>
                <span class="quality-score">${score}%</span>
            </div>
        `;

        if (issues.length > 0) {
            const issuesHtml = issues.map(issue => `<li>${issue}</li>`).join('');
            statusElement.innerHTML += `<ul class="photo-issues">${issuesHtml}</ul>`;
        }

        if (corrections.length > 0) {
            const correctionsHtml = corrections.map(correction => `<li>${correction}</li>`).join('');
            statusElement.innerHTML += `<div class="photo-corrections"><strong>Corrections:</strong><ul>${correctionsHtml}</ul></div>`;
        }

        this.photoValidationStates.set(photoId, { status, score, label });
    }

    /**
     * Get human-readable status label
     */
    getStatusLabel(status) {
        const labels = {
            'awaiting': 'Awaiting Photo',
            'checking': 'Checking Quality',
            'approved': 'Approved',
            'needs_improvement': 'Needs Improvement',
            'rejected': 'Rejected',
        };
        return labels[status] || 'Unknown';
    }

    /**
     * Check if all required photos are approved
     */
    checkPhotosReadiness(photoTypeRequirements = []) {
        const stats = {
            total: 0,
            approved: 0,
            needsImprovement: 0,
            rejected: 0,
            checking: 0,
        };

        for (const [photoId, state] of this.photoValidationStates) {
            stats.total++;
            if (state.status === 'approved') {
                stats.approved++;
            } else if (state.status === 'needs_improvement') {
                stats.needsImprovement++;
            } else if (state.status === 'rejected') {
                stats.rejected++;
            } else if (state.status === 'checking') {
                stats.checking++;
            }
        }

        const readinessPercent = stats.total > 0 ? Math.round((stats.approved / stats.total) * 100) : 0;
        return {
            ready: stats.rejected === 0 && stats.checking === 0 && stats.approved > 0,
            percent: readinessPercent,
            stats,
        };
    }

    /**
     * Display Photo Readiness Dashboard
     */
    showReadinessDashboard() {
        const readiness = this.checkPhotosReadiness();
        const dashboard = document.getElementById('photo-readiness-dashboard');

        if (!dashboard) return;

        const statusColor = readiness.stats.rejected > 0 ? '#EF4444' :
                          readiness.stats.checking > 0 ? '#3B82F6' :
                          readiness.stats.approved > 0 ? '#10B981' : '#6B7280';

        dashboard.innerHTML = `
            <div class="readiness-container">
                <div class="readiness-meter">
                    <div class="meter-background">
                        <div class="meter-fill" style="width: ${readiness.percent}%; background-color: ${statusColor}"></div>
                    </div>
                    <div class="meter-label">${readiness.percent}% Ready</div>
                </div>
                <div class="readiness-stats">
                    <div class="stat approved"><span>${readiness.stats.approved}</span> Approved</div>
                    <div class="stat needs-improvement"><span>${readiness.stats.needsImprovement}</span> Needs Improvement</div>
                    <div class="stat rejected"><span>${readiness.stats.rejected}</span> Rejected</div>
                    <div class="stat checking"><span>${readiness.stats.checking}</span> Checking</div>
                </div>
                <div class="readiness-status">
                    ${readiness.ready
                        ? '<span class="ready-badge">✓ Ready for Analysis</span>'
                        : '<span class="not-ready-badge">Upload or fix photos to analyze</span>'}
                </div>
            </div>
        `;
    }

    /**
     * Enable/disable Analyze button based on photo readiness
     */
    updateAnalyzeButtonState() {
        const analyzeBtn = document.getElementById('analyze-btn');
        if (!analyzeBtn) return;

        const readiness = this.checkPhotosReadiness();

        if (readiness.ready) {
            analyzeBtn.disabled = false;
            analyzeBtn.classList.remove('disabled');
            analyzeBtn.title = 'All required photos approved. Ready to analyze.';
        } else {
            analyzeBtn.disabled = true;
            analyzeBtn.classList.add('disabled');
            analyzeBtn.title = 'Upload approved photos before analyzing.';
        }
    }

    /**
     * Calculate confidence adjustment based on photo quality
     */
    getConfidenceAdjustment(photoId) {
        const result = this.validationCache.get(photoId);
        if (!result) return 1.0;

        // Map quality score to confidence multiplier
        // 85-100: 1.0x (full confidence)
        // 65-84: 0.8x (reduced confidence)
        // <65: 0.6x (low confidence)
        const score = result.quality_score;
        if (score >= 85) return 1.0;
        if (score >= 65) return 0.8;
        return 0.6;
    }
}

// Global validator instance
const photoValidator = new PhotoQualityValidator();

// Export for use in other modules
if (typeof module !== 'undefined' && module.exports) {
    module.exports = { PhotoQualityValidator, photoValidator };
}
