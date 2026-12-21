from gridwise.db import get_session_factory
from gridwise.demo.seed import DemoAlreadySeeded, seed_demo
from gridwise.documents.embeddings import get_embedder


def main() -> None:
    with get_session_factory()() as session:
        try:
            result = seed_demo(session, embedder=get_embedder())
        except DemoAlreadySeeded as exc:
            print(f"Nothing to do: {exc}")
            return
        session.commit()

    print("Seeded synthetic Acme Industries demo data.")
    print(f"  organization_id: {result.organization_id}")
    print(f"  geography_id:    {result.geography_id}")
    print(f"  factor_id:       {result.factor_id}")
    print(f"  indicators:      {', '.join(str(i) for i in result.indicator_ids)}")
    print("  All facility readings are synthetic and labelled as such.")
    print(f"  API key (shown once): {result.api_key}")


if __name__ == "__main__":
    main()
