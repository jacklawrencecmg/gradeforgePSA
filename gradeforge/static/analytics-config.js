/**
 * GradeForge Analytics Configuration
 * Google Analytics 4 Setup
 *
 * To enable analytics:
 * 1. Replace GOOGLE_ANALYTICS_ID with your GA4 Measurement ID
 * 2. Add this script tag to <head>:
 *    <script async src="https://www.googletagmanager.com/gtag/js?id=GOOGLE_ANALYTICS_ID"></script>
 *    <script src="/static/analytics-config.js"></script>
 */

// Google Analytics 4 Configuration
window.dataLayer = window.dataLayer || [];

function gtag() {
  dataLayer.push(arguments);
}

gtag('js', new Date());

// IMPORTANT: Replace 'G-XXXXXXXXXX' with your actual GA4 Measurement ID
// Get this from: Google Analytics > Admin > Property > Data Streams > Web
const GOOGLE_ANALYTICS_ID = 'G-XXXXXXXXXX'; // TODO: Set your GA4 ID

gtag('config', GOOGLE_ANALYTICS_ID, {
  'page_path': window.location.pathname,
  'page_title': document.title,
  'page_location': window.location.href
});

// Track key events
function trackEvent(eventName, eventData) {
  gtag('event', eventName, eventData);
}

// Event: Grade Analysis Submitted
function trackGradeAnalysis() {
  trackEvent('grade_analysis', {
    'event_category': 'grading',
    'event_label': 'analysis_submitted'
  });
}

// Event: Calculator Used
function trackCalculatorUse(calculatorType) {
  trackEvent('calculator_used', {
    'event_category': 'tools',
    'event_label': calculatorType
  });
}

// Event: Guide Viewed
function trackGuideView(guideId, guideTitle) {
  trackEvent('guide_viewed', {
    'event_category': 'content',
    'event_label': guideTitle,
    'guide_id': guideId
  });
}

// Event: Pricing Page Viewed
function trackPricingView() {
  trackEvent('pricing_viewed', {
    'event_category': 'conversion',
    'event_label': 'pricing_page'
  });
}

// Event: Contact Form Submitted
function trackContactSubmit() {
  trackEvent('contact_form', {
    'event_category': 'engagement',
    'event_label': 'form_submitted'
  });
}

// Event: Scroll Depth Tracking
function trackScrollDepth() {
  const scrollPercentage = (window.scrollY / (document.documentElement.scrollHeight - window.innerHeight)) * 100;
  if (scrollPercentage > 25 && scrollPercentage < 50) {
    trackEvent('scroll_depth', {
      'depth': '25%'
    });
  } else if (scrollPercentage > 50 && scrollPercentage < 75) {
    trackEvent('scroll_depth', {
      'depth': '50%'
    });
  } else if (scrollPercentage > 75) {
    trackEvent('scroll_depth', {
      'depth': '75%'
    });
  }
}

// Add scroll depth tracking
let scrollTracked = { 25: false, 50: false, 75: false };
window.addEventListener('scroll', function() {
  trackScrollDepth();
});

// Track outbound links
document.addEventListener('click', function(e) {
  const link = e.target.closest('a');
  if (link && link.href && link.href.startsWith('http') && !link.href.includes('gradeforge.app')) {
    trackEvent('outbound_click', {
      'event_category': 'engagement',
      'event_label': link.href
    });
  }
});

// Track time on page
let startTime = Date.now();
window.addEventListener('beforeunload', function() {
  const timeOnPage = Math.round((Date.now() - startTime) / 1000);
  trackEvent('page_time', {
    'event_category': 'engagement',
    'event_label': 'seconds_on_page',
    'value': timeOnPage
  });
});
