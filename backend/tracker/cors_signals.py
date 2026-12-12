from corsheaders.signals import check_request_enabled

PUBLIC_TRACKER_PREFIXES = (
    '/api/website-traker/collect/',
    '/api/website-traker/widget/config/',
    '/api/website-traker/chat/public/',
    '/api/tracking/',
    '/static/tracker/',
)


def cors_allow_public_tracker(sender, request, **kwargs):
    return request.path.startswith(PUBLIC_TRACKER_PREFIXES)


check_request_enabled.connect(cors_allow_public_tracker)
