import os
from evalforge import EvalForgeClient

with EvalForgeClient(
    os.getenv("EVALFORGE_URL", "http://localhost:18090"),
    os.environ["EVALFORGE_API_KEY"],
    os.environ["EVALFORGE_PROJECT_ID"],
) as client:
    for dataset in client.datasets.list():
        print(dataset["name"], dataset["id"])
