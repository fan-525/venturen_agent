import importlib
api = importlib.import_module('app.api')
routes = [getattr(r, 'path', None) for r in api.app.router.routes]
print('/hypergraph_image' in routes)
print([p for p in routes if p and 'hypergraph' in p])
