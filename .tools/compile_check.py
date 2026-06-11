import sys, os, py_compile, traceback
folders = [
    'dashboard', 'pages', 'genai', 'analytics', 'transformation', 'database', 'utils'
]
root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
errors = []
files = []
for f in folders:
    p = os.path.join(root, f)
    if not os.path.exists(p):
        continue
    for dirpath, dirnames, filenames in os.walk(p):
        for fn in filenames:
            if fn.endswith('.py'):
                fp = os.path.join(dirpath, fn)
                files.append(fp)
print(f'Found {len(files)} python files to check')
for fp in files:
    try:
        py_compile.compile(fp, doraise=True)
        print('OK:', os.path.relpath(fp, root))
    except Exception:
        tb = traceback.format_exc()
        print('ERROR:', os.path.relpath(fp, root))
        print(tb)
        errors.append((fp, tb))
print('\nSummary:')
print('Total files:', len(files))
print('Errors:', len(errors))
if errors:
    sys.exit(2)
else:
    sys.exit(0)
