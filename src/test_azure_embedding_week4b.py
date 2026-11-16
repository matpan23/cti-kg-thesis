"""Test minimo del deployment Azure Foundry per la Week 4b della tesi CTI.

Esecuzione (PowerShell):
    py -m pip install --upgrade openai
    py test_azure_embedding_week4b.py

La chiave viene chiesta a runtime e non e' salvata su disco.
"""

from getpass import getpass

from openai import APIConnectionError, APIStatusError, APITimeoutError, OpenAI

ENDPOINT = "https://mpanza13-8786-resource.services.ai.azure.com/openai/v1/"
DEPLOYMENT = "text-embedding-3-large"
EXPECTED_DIMENSIONS = 3072


def main() -> None:
    print("Test Azure Foundry - Week 4b (una sola richiesta)")
    key = getpass("Incolla la chiave API di questo deployment (non sara' mostrata): ").strip()
    if not key:
        raise SystemExit("Nessuna chiave inserita. Test interrotto.")

    client = OpenAI(base_url=ENDPOINT, api_key=key, timeout=45.0, max_retries=2)
    test_text = "A threat intelligence report describes a malware family and its infrastructure."

    try:
        result = client.embeddings.create(
            model=DEPLOYMENT,
            input=test_text,
            dimensions=EXPECTED_DIMENSIONS,
        )
    except APIStatusError as exc:
        print(f"Errore API HTTP {exc.status_code}: {exc.message}")
        raise SystemExit(1) from None
    except (APIConnectionError, APITimeoutError) as exc:
        print(f"Problema di rete o timeout: {exc}")
        raise SystemExit(1) from None

    embedding = result.data[0].embedding
    print(f"Deployment: {DEPLOYMENT}")
    print(f"Dimensioni ottenute: {len(embedding)}")
    if result.usage:
        print(f"Token consumati: {result.usage.total_tokens}")
    if len(embedding) != EXPECTED_DIMENSIONS:
        raise SystemExit("Dimensioni inattese: controllare il modello e la configurazione.")
    print("TEST RIUSCITO: il deployment risponde correttamente.")


if __name__ == "__main__":
    main()
