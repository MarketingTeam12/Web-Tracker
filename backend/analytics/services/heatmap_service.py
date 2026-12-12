from typing import Any


def get_clarity_heatmap_links(website: dict[str, Any]) -> dict[str, Any]:
    project_id = str(website.get('clarity_project_id', '')).strip()
    custom_dashboard = str(website.get('clarity_dashboard_url', '')).strip()

    if not project_id and not custom_dashboard:
        return {
            'configured': False,
            'project_id': '',
            'note': 'Configure clarity_project_id in analytics_websites.json to open Microsoft Clarity heatmaps and recordings.',
            'links': {},
        }

    base_url = custom_dashboard.rstrip('/') if custom_dashboard else f'https://clarity.microsoft.com/projects/view/{project_id}'
    return {
        'configured': True,
        'project_id': project_id,
        'note': 'Heatmaps and session recordings open directly in Microsoft Clarity.',
        'links': {
            'dashboard': f'{base_url}/dashboard',
            'click_heatmap': f'{base_url}/heatmaps?heatmapType=Click',
            'scroll_heatmap': f'{base_url}/heatmaps?heatmapType=Scroll',
            'area_heatmap': f'{base_url}/heatmaps?heatmapType=Area',
            'recordings': f'{base_url}/recordings',
        },
    }
