"""
Performance optimization middleware for Phase 15
Adds HTTP caching headers and performance optimizations
"""

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

class PerformanceMiddleware(BaseHTTPMiddleware):
    """Add performance optimization headers"""
    
    async def dispatch(self, request: Request, call_next) -> Response:
        response = await call_next(request)
        path = request.url.path
        
        # CSS & JS files: Cache for 1 year (long-term caching)
        if path.endswith(('.css', '.js')):
            response.headers['Cache-Control'] = 'public, max-age=31536000, immutable'
            response.headers['X-Content-Type-Options'] = 'nosniff'
        
        # SVG illustrations: Cache for 1 year
        elif path.endswith('.svg'):
            response.headers['Cache-Control'] = 'public, max-age=31536000, immutable'
        
        # Images: Cache for 1 year
        elif path.endswith(('.png', '.jpg', '.jpeg', '.webp', '.gif')):
            response.headers['Cache-Control'] = 'public, max-age=31536000, immutable'
        
        # HTML pages: Cache for 1 hour (can be updated)
        elif path.endswith('.html') or path == '/':
            response.headers['Cache-Control'] = 'public, max-age=3600, must-revalidate'
        
        # API responses: Cache for 5 minutes
        elif path.startswith('/api/'):
            response.headers['Cache-Control'] = 'private, max-age=300'
        
        # HTML index (served for SPA routes)
        else:
            response.headers['Cache-Control'] = 'public, max-age=3600, must-revalidate'
        
        # Security headers
        response.headers['X-Frame-Options'] = 'SAMEORIGIN'
        response.headers['X-XSS-Protection'] = '1; mode=block'
        
        # Enable compression
        response.headers['Vary'] = 'Accept-Encoding'
        
        return response
