import os

if os.environ.get("VECTOR_SELFTEST"):
    from .selftest import main
else:
    from .app import main

main()
