from app.api import get_hypergraph_image
from app.submission_store import load_submissions
subs = load_submissions()
project_id = subs[0].get('project_id')
resp = get_hypergraph_image(project_id)
print(type(resp))
print(hasattr(resp, 'status_code'))
if hasattr(resp, 'status_code'):
    print('status', resp.status_code)
    print('media_type', getattr(resp, 'media_type', None))
    print('path', getattr(resp, 'path', None))
else:
    print(resp)
