from app.api import get_target_record
from app.submission_store import load_submissions
subs = load_submissions()
print('len', len(subs))
if subs:
    rec = subs[0]
    pid = rec.get('project_id')
    print('pid repr:', repr(pid))
    print('pid type:', type(pid))
    print('record pid eq itself:', rec.get('project_id') == pid)
    print('target record found:', get_target_record(subs, pid, None) is not None)
    print('all project ids:', [repr(r.get('project_id')) for r in subs][:10])
