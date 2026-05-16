import urllib.request

for port in range(8110, 8120):
    url = f'http://127.0.0.1:{port}/student-workbench/app'
    try:
        with urllib.request.urlopen(url, timeout=2) as r:
            html = r.read().decode('utf-8', errors='replace')
            print('FOUND', port)
            print(html[:1500])
            break
    except Exception as e:
        continue
else:
    print('NO_SERVER')
