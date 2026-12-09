## D-001 Core logic in a shared pure-Python package
- Context: Lambda and analyze_stream.py must give identical numbers.
- Options: (a) duplicate code, (b) shared package, (c) do everything in SQL.
- Decision: (b). Reason: one place to test; Lambda stays dependency-free.
- Consequence: the package must not import boto3 or scikit-learn.