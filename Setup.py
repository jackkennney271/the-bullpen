from pathlib import Path

folders = [
    "app",
    "config",
    "data/raw",
    "data/processed",
    "data/cache",
    "database",
    "models/trained",
    "models/features",
    "scripts/download",
    "scripts/process",
    "scripts/train",
    "tests",
    "outputs",
]

for folder in folders:
    Path(folder).mkdir(parents=True, exist_ok=True)

print("✅ The Bullpen project structure has been created!")
