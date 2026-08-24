import os
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")

endpoint = os.getenv("AZURE_OPENAI_ENDPOINT", "").rstrip("/")
api_key = os.getenv("AZURE_OPENAI_API_KEY", "")
deployment = os.getenv("AZURE_OPENAI_DEPLOYMENT", "")

missing = [
    name
    for name, value in {
        "AZURE_OPENAI_ENDPOINT": endpoint,
        "AZURE_OPENAI_API_KEY": api_key,
        "AZURE_OPENAI_DEPLOYMENT": deployment,
    }.items()
    if not value or value.startswith("PASTE_") or value.startswith("YOUR_")
]
if missing:
    raise RuntimeError(f"Complete these variables in .env: {', '.join(missing)}")

client = OpenAI(
    base_url=f"{endpoint}/openai/v1/",
    api_key=api_key,
)

class ExtractedEntity(BaseModel):
    nome: str = Field(description="Entity name exactly as it appears in the input sentence")
    tipo: str = Field(description="Free-form semantic type inferred from the sentence; no fixed ontology")

sentence = "APT28 deployed the HeadLace backdoor against European government organizations."

completion = client.beta.chat.completions.parse(
    model=deployment,
    messages=[
        {
            "role": "system",
            "content": (
                "Extract the main named entity from the CTI sentence. "
                "Return its exact surface name and a concise free-form semantic type. "
                "Do not choose from a predefined ontology."
            ),
        },
        {"role": "user", "content": sentence},
    ],
    response_format=ExtractedEntity,
)

parsed = completion.choices[0].message.parsed
if parsed is None:
    raise RuntimeError("The model did not return a parsed structured output.")

print("STRUCTURED_OUTPUT_SMOKE_OK")
print(parsed.model_dump_json(indent=2))
