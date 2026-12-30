/**
 * Premium Analysis Progress Manager
 * Handles display and real-time updates of card analysis progress
 */

// The Fly proxy can send consecutive requests to different machines. Route the
// upload directly, since replaying a multipart body may exceed the proxy limit.
function analysisHeaders(instance) {
    return typeof instance === 'string' && /^[0-9a-f]{14}$/.test(instance)
        ? {'Fly-Force-Instance-Id': instance} : {};
}

class AnalysisProgressManager {
    constructor() {
        this.analysisId = null;
        this.instance = null;
        this.progressData = null;
        this.pollInterval = null;
        this.updateInterval = 500; // Update every 500ms
        this.startTime = null;
    }

    /**
     * Show the progress view and start tracking
     */
    async show(uploadedPhotos = 2, instance = null) {
        this.stopPolling();
        this.analysisId = null;
        this.instance = null;
        this.progressData = null;
        clearTimeout(this.closeTimer);
        // Ensure progress HTML is loaded
        if (!document.getElementById('analysis-progress-container')) {
            await this.loadProgressHTML();
        }

        // Show the progress container
        document.getElementById('analysis-progress-container').style.display = 'block';

        this.updateCircularProgress(0);
        this.updateStages(Array.from(document.querySelectorAll('.progress-stages [data-stage]'),
            el => ({name: el.dataset.stage, status: 'pending'})));
        this.updateStatusMessage('Preparing photos…');
        const error = document.getElementById('progress-error');
        if (error) error.style.display = 'none';
        // Bound tracking setup separately from the grading transaction.
        const abort=new AbortController();
        const timer=setTimeout(()=>abort.abort(),10000);
        try {
            const response = await fetch('/api/analyze/start?total_photos=' + encodeURIComponent(uploadedPhotos), { method: 'POST', headers: analysisHeaders(instance), signal: abort.signal });
            if (!response.ok) throw new Error('Failed to start analysis tracking');
            const result = await response.json();
            this.analysisId = result.analysis_id;
            this.instance = result.analysis_instance;
            this.startTime = Date.now();

            // Initialize with uploaded photo count
            this.updateStatistics({ photos_processed: 0, total_photos: uploadedPhotos, features_evaluated: 0, total_features: result.total_features, elapsed_seconds: 0 });

            // Start polling for progress
            this.startPolling();
        } catch (error) {
            console.error('Error starting analysis progress:', error);
            this.close(); // Tracking unavailable; the actual analysis request can still proceed.
        } finally {clearTimeout(timer);}
    }

    /**
     * Load the progress HTML component
     */
    async loadProgressHTML() {
        const abort=new AbortController();
        const timer=setTimeout(()=>abort.abort(),5000);
        try {
            const response = await fetch('/static/analysis_progress.html',{signal:abort.signal});
            if (!response.ok) throw new Error('Failed to load progress HTML');
            const html = await response.text();
            const container = document.createElement('div');
            container.innerHTML = html;
            document.body.appendChild(container.firstElementChild);
        } catch (error) {
            console.error('Error loading progress HTML:', error);
            // Fallback: create inline container
            this.createFallbackProgressContainer();
        } finally {clearTimeout(timer);}
    }

    /**
     * Create fallback progress container if HTML loading fails
     */
    createFallbackProgressContainer() {
        const container = document.createElement('div');
        container.id = 'analysis-progress-container';
        container.style.display = 'none';
        container.innerHTML = '<p>Analysis in progress...</p>';
        document.body.appendChild(container);
    }

    /**
     * Start polling for progress updates
     */
    startPolling() {
        this.pollInterval = setInterval(() => {
            this.fetchProgress();
        }, this.updateInterval);
    }

    /**
     * Stop polling for progress updates
     */
    stopPolling() {
        this.pollRequest?.abort();
        this.pollRequest=null;
        if (this.pollInterval) {
            clearInterval(this.pollInterval);
            this.pollInterval = null;
        }
    }

    /**
     * Fetch current progress from backend
     */
    async fetchProgress() {
        const id = this.analysisId;
        if (!id || this.pollRequest) return;
        const request=new AbortController();
        this.pollRequest=request;
        const timer=setTimeout(()=>request.abort(),10000);

        try {
            const response = await fetch(`/api/analyze/${id}/progress`, {headers: analysisHeaders(this.instance),signal:request.signal});
            if (!response.ok) {
                console.error('Failed to fetch progress:', response.status);
                return;
            }

            const progress = await response.json();
            if (id !== this.analysisId || !this.pollInterval || request.signal.aborted) return;
            this.progressData = progress;
            this.updateProgressUI(progress);

            // Check if complete or failed
            if (progress.is_complete) {
                this.onAnalysisComplete(progress.grading_status);
            } else if (progress.is_failed) {
                this.showError(progress.current_stage, progress.error_message, 'ANALYSIS_FAILED');
            }
        } catch (error) {
            if (!request.signal.aborted) console.error('Error fetching progress:', error);
        } finally {
            clearTimeout(timer);
            if(this.pollRequest===request)this.pollRequest=null;
        }
    }

    /**
     * Update the progress UI with current data
     */
    updateProgressUI(progress) {
        // Update circular progress
        const percentage = Math.round(progress.overall_progress);
        this.updateCircularProgress(percentage);

        // Update statistics
        this.updateStatistics({
            photos_processed: progress.photos_processed,
            total_photos: progress.total_photos,
            features_evaluated: progress.features_evaluated,
            total_features: progress.total_features,
            elapsed_seconds: progress.elapsed_seconds,
        });

        // Update stages
        this.updateStages(progress.stages);

        // Update message
        const messages={
            'Photo Validation':'Reviewing your photographs',
            'Image Optimization':'Inspecting card details and comparing photographs',
            'Card identification':'Identifying your card',
            'Centering Analysis':'Checking centering',
            'Corner Analysis':'Reviewing corners',
            'Edge Analysis':'Reviewing edges',
            'Surface Analysis':'Reviewing the surface',
            'Structural Integrity':'Checking card structure',
            'Additional Defect Detection':'Reviewing possible damage',
            'Projected PSA Grade Calculation':'Calculating your predicted grade',
            'Confidence Score Calculation':'Checking how much evidence is available',
            'Generating Comprehensive Report':'Preparing your results'
        };
        this.updateStatusMessage(messages[progress.current_stage] || 'Reviewing your photographs');
    }

    /**
     * Update the circular progress indicator
     */
    updateCircularProgress(percentage) {
        const circle = document.querySelector('.progress-arc');
        const percentageEl = document.getElementById('progress-percentage');

        if (circle) {
            const radius = 70;
            const circumference = 2 * Math.PI * radius;
            const offset = circumference - (percentage / 100) * circumference;
            circle.style.strokeDashoffset = offset;
        }

        if (percentageEl) {
            percentageEl.textContent = percentage;
        }
    }

    /**
     * Update statistics display
     */
    updateStatistics(stats) {
        const photosEl = document.getElementById('stat-photos');
        const featuresEl = document.getElementById('stat-features');
        const elapsedEl = document.getElementById('stat-elapsed');

        if (photosEl && stats.photos_processed !== undefined && stats.total_photos !== undefined) {
            photosEl.textContent = `${stats.photos_processed}/${stats.total_photos}`;
        }

        if (featuresEl && stats.features_evaluated !== undefined) {
            const total = stats.total_features ?? '—';
            featuresEl.textContent = `${stats.features_evaluated}/${total}`;
        }

        if (elapsedEl && stats.elapsed_seconds !== undefined) {
            const seconds = Math.round(stats.elapsed_seconds);
            elapsedEl.textContent = `${seconds}s`;
        }
    }

    /**
     * Update the analysis stages checklist
     */
    updateStages(stages) {
        const stagesContainer = document.querySelector('.progress-stages');
        if (!stagesContainer) return;

        stages.forEach(stage => {
            const stageEl = document.querySelector(`[data-stage="${stage.name}"]`);
            if (!stageEl) return;

            const iconEl = stageEl.querySelector('.stage-status-icon');
            const statusEl = stageEl.querySelector('.stage-status');
            const nameEl = stageEl.querySelector('.stage-name');

            // Update icon
            iconEl.className = 'stage-status-icon ' + stage.status;
            if (stage.status === 'completed') {
                iconEl.textContent = '✓';
            } else if (stage.status === 'failed') {
                iconEl.textContent = 'x';
            } else if (stage.status === 'processing') {
                iconEl.textContent = '';
            } else if (stage.status === 'unable_to_assess') {
                iconEl.textContent = '—';
            } else if (stage.status === 'warning') {
                iconEl.textContent = '!';
            } else iconEl.textContent = '';

            // Update status text
            statusEl.className = 'stage-status ' + stage.status + '-text';
            statusEl.textContent = this.formatStatusText(stage.status);

            // Update stage name color
            if (stage.status === 'pending') {
                stageEl.classList.add('pending');
            } else {
                stageEl.classList.remove('pending');
            }
        });
    }

    /**
     * Format status text for display
     */
    formatStatusText(status) {
        const statusMap = {
            'pending': 'Pending',
            'processing': 'Processing',
            'completed': 'Complete',
            'failed': 'Failed',
            'unable_to_assess': 'Unable to Assess',
            'warning': 'Partial',
        };
        return statusMap[status] || status;
    }

    /**
     * Update status message
     */
    updateStatusMessage(message) {
        const messageEl = document.getElementById('progress-message-text');
        if (messageEl) {
            messageEl.textContent = message || 'Processing...';
        }
    }

    /**
     * Show error state
     */
    showError(stage, message, errorCode) {
        this.stopPolling();

        const errorContainer = document.getElementById('progress-error');
        const stageEl = document.getElementById('error-stage');
        const messageEl = document.getElementById('error-message');
        const referenceEl = document.getElementById('error-reference');
        const retryBtn = document.getElementById('error-retry-btn');

        if (errorContainer) {
            stageEl.textContent = `Failed: ${stage}`;
            messageEl.textContent = 'Check your photos and try again.';
            referenceEl.textContent = `Error Code: ${errorCode} | Analysis ID: ${this.analysisId}`;
            errorContainer.style.display = 'block';

            retryBtn.onclick = () => this.onRetryClick();
        }
    }

    /**
     * Handle analysis completion
     */
    onAnalysisComplete(gradingStatus) {
        this.stopPolling();
        this.updateCircularProgress(100);

        // Show completion message
        const messageEl = document.getElementById('progress-message-text');
        if (messageEl) {
            messageEl.textContent = gradingStatus==='insufficient_evidence'?'Report saved. Insufficient grading evidence.':
                gradingStatus==='partial'?'Partial report saved. No single grade established.':'Report saved. Preparing results…';
        }

        // Brief delay before closing progress view
        clearTimeout(this.closeTimer);
        this.closeTimer = setTimeout(() => {
            this.close();
        }, 1500);
    }

    /**
     * Close the progress view
     */
    close() {
        this.stopPolling();
        const container = document.getElementById('analysis-progress-container');
        if (container) {
            container.style.display = 'none';
        }
    }

    /**
     * Handle retry button click
     */
    onRetryClick() {
        // Reset and close
        this.close();

        // The form owns request locking and readiness, including partial submissions.
        if(!submitting) document.getElementById('form')?.requestSubmit();
    }
}

// Global instance
const analysisProgressManager = new AnalysisProgressManager();

// Load CSS if not already present
document.addEventListener('DOMContentLoaded', () => {
    // CSS is loaded via design-system.css
});
